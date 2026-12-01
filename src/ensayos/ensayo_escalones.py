"""Ensayos de carga de CPU, por escalones (calibración, Fase 1) o con perfil variable (validación de MOD-001, Fase 2).

Perfil escalones. Carga al 25, 50, 75 y 100 % con mesetas y enfriamientos entre ellas.
Perfil variable. Unos 20 min que imitan uso real (juego con carga media que fluctúa, compilación a ráfagas del 100 %,
pausas y una carga larga del 100 %), aleatorio pero reproducible con la semilla. No lee sensores, porque el conector
(tarea programada) ya registra todo de forma continua. Marca cada fase en el bus con el tag GD.PC1.ensayo.fase, de
modo que queda guardada en el lago y en el historian junto a la telemetría. No modifica el límite del procesador.

Seguridad. Escucha la temperatura del paquete en el bus y corta la carga si llega a la temperatura de corte (95 °C por
defecto) durante el tiempo indicado (0 s, al instante, por defecto) o si deja de recibirla. El fichero de fases se
escribe línea a línea, de modo que se conserva aunque el ensayo se interrumpa.

Rendimiento. Cada proceso cuenta los millones de iteraciones que completa y el total acumulado se escribe en la
columna trabajo del fichero de fases, de modo que la pérdida de rendimiento por el límite se mide como cociente de
trabajo entre dos ensayos con el mismo perfil (REQ-0141). Perfil escalones con --niveles (por defecto 25,50,75,100).
Uso. .venv\\Scripts\\python.exe src\\ensayos\\ensayo_escalones.py [--meseta 480] [--enfriamiento 300] [--reposo 180]
"""
import argparse
import csv
import ctypes
import json
import multiprocessing as mp
import random
import time
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
NIVELES = (25, 50, 75, 100)
T_CORTE = 95.0


def ahora_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sin_ecoqos():
    class PPT(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    p = PPT(1, 1, 0)
    return bool(k32.SetProcessInformation(k32.GetCurrentProcess(), 4, ctypes.byref(p), ctypes.sizeof(p)))


def mantener_despierto():
    """Impide la suspensión y el apagado de pantalla mientras dura el proceso (sin cambiar la configuración).
    Sin esto, con batería y sin actividad, el equipo entra en espera moderna y congela la carga (22/11)."""
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000001, 0x00000002
    k32 = ctypes.WinDLL("kernel32")
    k32.SetThreadExecutionState.argtypes = [wintypes.DWORD]
    k32.SetThreadExecutionState.restype = wintypes.DWORD
    return bool(k32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED))


def trabajador(nivel, activo, trabajo=None, i=0):
    """Un proceso por hilo lógico. Trabaja nivel % de cada ventana de 100 ms (ciclo de trabajo).
    Suma en trabajo[i] los millones de iteraciones completadas (contador propio, sin bloqueo)."""
    sin_ecoqos()
    x = 1.0001
    while True:
        n = nivel.value
        if not activo.value or n <= 0:
            time.sleep(0.1)
            continue
        t0 = time.perf_counter()
        fin = t0 + 0.1 * n / 100
        it = 0
        while time.perf_counter() < fin:
            for _ in range(200):
                x = (x * 1.0001 + 1.0) ** 0.5
            it += 200
        if trabajo is not None:
            trabajo[i] += it / 1e6
        resto = 0.1 - (time.perf_counter() - t0)
        if resto > 0:
            time.sleep(resto)


def plan_variable(semilla, reposo=120):
    """Perfil de unos 20 min con bloques de juego, compilación, pausas y una carga sostenida."""
    rnd = random.Random(semilla)
    plan = [("reposo", 0, reposo)]
    k = [0]

    def seg(nivel, dur):
        k[0] += 1
        plan.append((f"v{k[0]:02d}_{nivel}", nivel, dur))
    bloques = ["juego", "compilacion", "sostenida", "juego", "compilacion"]
    rnd.shuffle(bloques)
    for b in bloques:
        if b == "juego":
            t = 0
            while t < 180:
                d = rnd.randint(10, 25)
                seg(rnd.choice([40, 50, 55, 60, 65, 70, 80]), d)
                t += d
        elif b == "compilacion":
            for _ in range(3):
                seg(100, rnd.randint(30, 90))
                seg(10, rnd.randint(10, 30))
        else:
            seg(100, 180)
        seg(0, rnd.randint(45, 90))
    return plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--perfil", choices=["escalones", "variable"], default="escalones")
    ap.add_argument("--semilla", type=int, default=1)
    ap.add_argument("--etiqueta", default="")
    ap.add_argument("--t-corte", type=float, default=T_CORTE)
    ap.add_argument("--corte-sostenido", type=float, default=0, help="segundos seguidos por encima de la temperatura de corte")
    ap.add_argument("--niveles", default="25,50,75,100", help="niveles del perfil escalones, separados por comas")
    ap.add_argument("--meseta", type=float, default=480)
    ap.add_argument("--enfriamiento", type=float, default=300)
    ap.add_argument("--reposo", type=float, default=180)
    a = ap.parse_args()
    import paho.mqtt.client as mqtt
    env = dict(l.split("=", 1) for l in (RAIZ / "config" / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
    estado = {"T": None, "t": 0.0}

    def al_mensaje(c, u, m):
        d = json.loads(m.payload)
        if d.get("v") is not None:
            estado["T"], estado["t"] = float(d["v"]), time.monotonic()

    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="gd-ensayo")
    cli.username_pw_set(env["MQTT_USER_SIMULADOR"], env["MQTT_PASS_SIMULADOR"])
    cli.on_message = al_mensaje
    cli.connect(env["MQTT_HOST"], int(env["MQTT_PORT"]))
    cli.subscribe("gd/pc1/tag/PC1.CPU.temperature")
    cli.loop_start()
    seq = [0]

    def marcar(fase):
        seq[0] += 1
        m = {"t": "GD.PC1.ensayo.fase", "v": fase, "q": 0, "k": 0, "ts": ahora_iso(), "src": "real", "seq": seq[0]}
        cli.publish("gd/pc1/gd/GD.PC1.ensayo.fase", json.dumps(m), qos=1, retain=True)
        with open(out, "a", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow([m["ts"], fase, round(sum(trabajo), 3)])
        print(f"{m['ts']}  fase {fase}", flush=True)

    if a.perfil == "variable":
        plan = plan_variable(a.semilla)
    else:
        plan = [("reposo", 0, a.reposo)]
        for n in [int(x) for x in a.niveles.split(",")]:
            plan += [(f"carga_{n}", n, a.meseta), (f"enfriamiento_{n}", 0, a.enfriamiento)]
    total = sum(p[2] for p in plan)
    print(f"Equipo despierto durante el ensayo {mantener_despierto()}", flush=True)
    print(f"Ensayo {a.perfil} {a.etiqueta}, {len(plan)} fases, {total / 60:.0f} min. EcoQoS excluido {sin_ecoqos()}", flush=True)

    nivel, activo = mp.Value("i", 0), mp.Value("b", True)
    trabajo = mp.Array("d", mp.cpu_count(), lock=False)
    procs = [mp.Process(target=trabajador, args=(nivel, activo, trabajo, i), daemon=True) for i in range(mp.cpu_count())]
    for p in procs:
        p.start()
    corte = False
    sello = datetime.now().strftime("%Y%m%d_%H%M")
    prefijo = f"{a.perfil}{('_' + a.etiqueta) if a.etiqueta else ''}"
    out = RAIZ / "data" / "ensayos" / f"{prefijo}_{sello}_fases.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerow(["ts_utc", "fase", "trabajo"])
    print(f"Corte de seguridad a {a.t_corte} °C durante {a.corte_sostenido} s", flush=True)
    try:
        for fase, n, dur in plan:
            if corte and n > 0:
                continue
            marcar(fase)
            nivel.value = n
            t0 = time.monotonic()
            caliente = 0
            while time.monotonic() - t0 < dur:
                time.sleep(1)
                T = estado["T"]
                sin_datos = time.monotonic() - estado["t"] > 10
                caliente = caliente + 1 if (T is not None and T >= a.t_corte) else 0
                if n > 0 and (caliente > a.corte_sostenido or sin_datos):
                    nivel.value = 0
                    corte = True
                    marcar(f"corte_seguridad_{'temperatura' if not sin_datos else 'sin_datos'}")
                    break
                if dur >= 60 and int(time.monotonic() - t0) % 60 == 0:
                    print(f"  {fase} {int(time.monotonic() - t0):4d} s  T={T}", flush=True)
        marcar("fin")
    finally:
        nivel.value = 0
        activo.value = False
        for p in procs:
            p.terminate()
        cli.loop_stop()
        print("Fases guardadas en", out, flush=True)


if __name__ == "__main__":
    mp.freeze_support()
    main()
