"""Prueba de una instalación del gemelo con el activo virtual (REQ-0121, condición mínima 7.2 de la guía).

Se ejecuta en la máquina de destino después de src\\infra\\instalar.ps1 -Perfil sim y recorre la cadena completa con
el activo virtual. Activo (simulador), bus, modelo, servicio de control, almacenamiento y usuario (cuadro de mando).

  1. Integridad del paquete, cada fichero frente a la suma SHA-256 de manifiesto.json (si existe)
  2. Contenedores del proyecto en marcha, plataforma, servicios y simulador
  3. Señales del activo virtual cada segundo con V, Q, K, marca UTC y src sim
  4. Predicción a 30 s del modelo y latido de cada servicio
  5. Cuadro de mando en 127.0.0.1 (página y API) y un escenario de 10 min respondido
  6. Bucle cerrado sobre el activo virtual. Se sube la carga simulada al 100 % y el control tiene que bajar el límite
     virtual antes del freno, sin una sola orden al límite real. Después se quita la carga y tiene que volver al 100 %
  7. Datos guardados en el lago y en el historian

No registra el nombre del equipo. Guarda una huella (SHA-256 truncada del MachineGuid de Windows) para distinguir una
máquina de otra sin identificarla.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\prueba_instalacion.py [--proyecto gemelo-termico] [--puerto 8550]
Resultado en docs/verificacion/prueba_instalacion_AAAAMMDD_HHMM.json
"""
import argparse
import collections
import hashlib
import json
import platform
import subprocess
import sys
import time
import urllib.request
import winreg
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402

SERVICIOS = ["mosquitto", "influxdb", "registrador", "modelo", "control", "usuario", "simulador"]
LATIDOS = ["modelo", "control", "registrador", "simulador", "diagnostico", "alertas", "escenarios"]

recibidos = collections.defaultdict(list)     # tema, [(monotonic, dict)]


def al_mensaje(tema, d):
    if isinstance(d, dict):
        d["_rx"] = time.time()                 # hora de llegada, para medir el desfase de la marca UTC
    recibidos[tema].append((time.monotonic(), d))


def http(ruta, puerto, datos=None, timeout=10):
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", method="POST" if datos is not None else "GET",
                                 data=None if datos is None else json.dumps(datos).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        cuerpo = r.read()
        return r.status, (json.loads(cuerpo) if r.headers.get("content-type", "").startswith("application/json") else None)


def esperar(cond, segundos, paso=0.5):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        v = cond()
        if v:
            return v
        time.sleep(paso)
    return None


def equipo():
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as k:
            guid = winreg.QueryValueEx(k, "MachineGuid")[0]
        huella = hashlib.sha256(guid.encode()).hexdigest()[:12]
    except OSError:
        huella = None
    cpu = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"], capture_output=True, text=True).stdout.strip()
    docker = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"], capture_output=True, text=True).stdout.strip()
    return {"huella_equipo": huella, "windows": platform.version(), "procesador": cpu, "python": platform.python_version(),
            "docker": docker, "carpeta": RAIZ.name}


def manifiesto():
    f = RAIZ / "manifiesto.json"
    if not f.exists():
        return None, "sin manifiesto.json, la instalación no viene de un paquete"
    m = json.loads(f.read_text(encoding="utf-8"))["ficheros"]
    malos = [r for r, x in m.items() if not (RAIZ / r).exists() or hashlib.sha256((RAIZ / r).read_bytes()).hexdigest() != x["sha256"]]
    return not malos, f"{len(m) - len(malos)} de {len(m)} ficheros con la suma correcta" + (f", distintos {malos[:5]}" if malos else "")


def contenedores(proyecto):
    r = subprocess.run(["docker", "ps", "--filter", f"label=com.docker.compose.project={proyecto}", "--format",
                        '{{.Label "com.docker.compose.service"}} {{.State}}'], capture_output=True, text=True)
    estado = dict(l.split() for l in r.stdout.splitlines() if l.strip())
    faltan = [s for s in SERVICIOS if estado.get(s) != "running"]
    return not faltan, f"en marcha {sorted(k for k, v in estado.items() if v == 'running')}" + (f", faltan {faltan}" if faltan else "")


def main():
    ap = argparse.ArgumentParser()
    env = gdbus.leer_env()
    defecto = env.get("IMAGEN_SERVICIOS", "gemelo-termico-servicios").removesuffix("-servicios")
    ap.add_argument("--proyecto", default=defecto)
    ap.add_argument("--puerto", type=int, default=8550)
    ap.add_argument("--segundos", type=int, default=60, help="ventana de observación de las señales")
    a = ap.parse_args()
    inicio = datetime.now(timezone.utc)
    pruebas = {}

    def anotar(nombre, ok, detalle):
        pruebas[nombre] = {"ok": bool(ok), "detalle": detalle}
        print(f"  {'OK   ' if ok else 'FALLA'} {nombre}. {detalle}")

    print(f"Prueba de la instalación del proyecto {a.proyecto} en {RAIZ}")
    ok, det = manifiesto()
    if ok is not None:
        anotar("paquete", ok, det)
    anotar("contenedores", *contenedores(a.proyecto))

    bus = gdbus.Servicio("prueba-instalacion", "IHM", {"gd/pc1/#": al_mensaje}, env=env)
    bus.arrancar()
    if not esperar(bus.conectado, 15):
        anotar("bus", False, "no se pudo conectar al bus con el usuario IHM")
        return guardar(inicio, pruebas, a)
    anotar("bus", True, "conectado con el usuario IHM, credenciales generadas en esta instalación")

    # 3 y 4, señales, modelo y latidos durante la ventana
    t0 = time.monotonic()
    time.sleep(a.segundos)
    temp = [(t, d) for t, d in recibidos["gd/pc1/tag/PC1.CPU.temperature"] if t >= t0]
    campos = all({"t", "v", "q", "k", "ts", "src", "seq"} <= set(d) for _, d in temp)
    sim = all(d.get("src") == "sim" for _, d in temp)
    desfase = [abs(d["_rx"] - datetime.fromisoformat(d["ts"].replace("Z", "+00:00")).timestamp()) for _, d in temp] if temp else [99]
    huecos = [b[0] - x[0] for x, b in zip(temp, temp[1:])]
    periodo = (temp[-1][0] - temp[0][0]) / (len(temp) - 1) if len(temp) > 1 else None
    anotar("senales", len(temp) >= a.segundos * 0.9 and campos and sim and max(desfase) < 3 and max(huecos or [9]) < 2.5,
           f"{len(temp)} muestras de PC1.CPU.temperature en {a.segundos} s, periodo medio {periodo and round(periodo, 2)} s, "
           f"hueco máximo {round(max(huecos or [0]), 2)} s, campos V Q K y marca {'completos' if campos else 'incompletos'}, "
           f"src {'sim' if sim else 'mezclado'}, desfase de la marca UTC {round(max(desfase), 2)} s")
    t30 = [d for t, d in recibidos["gd/pc1/gd/GD.PC1.temperature.forecast30"] if t >= t0]
    anotar("modelo", len(t30) >= a.segundos * 0.8, f"{len(t30)} predicciones a 30 s, última {t30[-1]['v'] if t30 else None} °C")
    vivos = {n: sum(1 for t, d in recibidos[f"gd/pc1/latido/{n}"] if t >= t0 and d.get("estado") not in ("caido", "parado")) for n in LATIDOS}
    anotar("latidos", all(vivos.values()), ", ".join(f"{n} {c}" for n, c in vivos.items()))

    # 5, cuadro de mando y escenario
    try:
        s1, _ = http("/", a.puerto)
        s2, mod = http("/api/modelo", a.puerto)
        anotar("cuadro_de_mando", s1 == 200 and s2 == 200, f"página {s1}, API {s2}, modelo {mod and mod.get('version')}")
        _, r = http("/api/escenario", a.puerto, {"tipo": "mantener"})
        t_pet = time.monotonic()
        res = esperar(lambda: next((d for t, d in recibidos["gd/pc1/escenario/resultado"] if d.get("id") == r["id"]), None), 20)
        anotar("escenario", res is not None and res.get("ok"),
               f"mantener la carga 10 min, respuesta en {round(time.monotonic() - t_pet, 2)} s" if res else "sin respuesta en 20 s")
    except OSError as e:
        anotar("cuadro_de_mando", False, f"no responde en 127.0.0.1:{a.puerto} ({e})")

    # 6, bucle cerrado sobre el activo virtual
    try:
        http("/api/modo", a.puerto, {"modo": "automatico"})
        n_real = len(recibidos["gd/pc1/cmd/powerlimit"])
        t_carga = time.monotonic()
        http("/api/sim/config", a.puerto, {"carga": 100})

        def orden(cond):
            return next((d for t, d in recibidos["gd/pc1/sim/cmd/powerlimit"] if t >= t_carga and cond(d.get("v"))), None)
        baja = esperar(lambda: orden(lambda v: isinstance(v, (int, float)) and v < 100), 150)
        t_baja = time.monotonic() - t_carga
        temps = [d["v"] for t, d in recibidos["gd/pc1/tag/PC1.CPU.temperature"] if t >= t_carga and isinstance(d.get("v"), (int, float))]
        anotar("bucle_baja", baja is not None and max(temps or [0]) < 94,
               f"orden al {baja['v']} % a los {round(t_baja, 1)} s de subir la carga, máximo {max(temps or [0])} °C" if baja else "sin orden en 150 s")
        t_quita = time.monotonic()
        http("/api/sim/config", a.puerto, {"carga": 0})
        sube = esperar(lambda: next((d for t, d in recibidos["gd/pc1/sim/cmd/powerlimit"] if t >= t_quita and d.get("v") == 100), None), 240)
        anotar("bucle_restituye", sube is not None,
               f"vuelta al 100 % a los {round(time.monotonic() - t_quita, 1)} s de quitar la carga" if sube else "sin vuelta al 100 % en 240 s")
        reales = recibidos["gd/pc1/cmd/powerlimit"][n_real:]
        anotar("sin_ordenes_reales", not reales, f"{len(reales)} órdenes al límite real durante la prueba")
    except OSError as e:
        anotar("bucle_baja", False, f"el cuadro de mando no aceptó la orden ({e})")

    # 7, almacenamiento
    dia = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lago = RAIZ / "data" / "lago" / f"{dia}.jsonl"
    n_lago = sum(1 for l in lago.read_text(encoding="utf-8").splitlines() if '"src": "sim"' in l or '"src":"sim"' in l) if lago.exists() else 0
    anotar("lago", n_lago > a.segundos, f"{n_lago} mensajes del activo virtual en data/lago/{lago.name}")
    try:
        from influxdb_client import InfluxDBClient
        minutos = int((datetime.now(timezone.utc) - inicio).total_seconds() / 60) + 1
        q = (f'from(bucket: "{env["INFLUX_BUCKET"]}") |> range(start: -{minutos}m) '
             f'|> filter(fn: (r) => r._measurement == "tag" and r.t == "PC1.CPU.temperature" and r.src == "sim" and r._field == "v") |> count()')
        with InfluxDBClient(url=env.get("INFLUX_URL", "http://127.0.0.1:8086"), token=env["INFLUX_TOKEN"], org=env["INFLUX_ORG"]) as c:
            n_hist = sum(r.get_value() for tabla in c.query_api().query(q) for r in tabla.records)
        anotar("historian", n_hist > a.segundos, f"{n_hist} puntos de PC1.CPU.temperature del activo virtual en InfluxDB")
    except Exception as e:  # noqa: BLE001
        anotar("historian", False, f"consulta fallida ({e})")
    bus.cerrar()
    return guardar(inicio, pruebas, a)


def guardar(inicio, pruebas, a):
    ok = all(p["ok"] for p in pruebas.values())
    res = {"fecha_utc": inicio.isoformat(timespec="seconds"), "proyecto": a.proyecto, "equipo": equipo(), "pruebas": pruebas,
           "veredicto": {"REQ-0121": ok}}
    out = RAIZ / "docs" / "verificacion" / f"prueba_instalacion_{datetime.now():%Y%m%d_%H%M}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"REQ-0121 {'cumple' if ok else 'no cumple'}. Resultado en {out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
