"""Prueba de la restitución al arrancar el equipo (REQ-0080, parte del arranque, antes REQ-0081).

El estado máximo del procesador sobrevive a los reinicios. Si el equipo se apaga de golpe con el límite por debajo del
100 %, el vigilante tiene que dejarlo al 100 % al arrancar. En un apagado normal el conector y el vigilante ya lo
devuelven al 100 % antes de salir, así que la prueba los detiene a la fuerza para reproducir un corte.

Paso 1, como administrador y con el cargador conectado.
    .venv\\Scripts\\python.exe src\\verificacion\\prueba_reinicio.py preparar
  Detiene a la fuerza el vigilante y el conector (sin su parada ordenada), deja el límite al 80 % en las tres clases
  de núcleo, lo comprueba, guarda data/verificacion/reinicio_pendiente.json y reinicia el equipo tras una cuenta
  atrás de 5 s. Con Ctrl+C se cancela y se deja el 100 %. El 80 % es un valor seguro, solo enfría el equipo.
  El reinicio cierra a la fuerza las aplicaciones abiertas (shutdown /f), porque si una lo retrasa la tarea del
  vigilante lo relanza al minuto y restituye el 100 % antes del reinicio (24/11, primer intento). Guardar antes el trabajo.
Paso 2, después de iniciar sesión, sin administrador. Esperar a que pase un minuto tras entrar.
    .venv\\Scripts\\python.exe src\\verificacion\\prueba_reinicio.py comprobar
  Lee el límite actual por clase, busca en data/logs/vigilante.log la restitución del arranque y guarda el resultado
  en docs/verificacion/prueba_reinicio_AAAAMMDD_HHMM.json.
"""
import ast
import ctypes
import json
import os
import re
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import psutil

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import potencia  # noqa: E402

PENDIENTE = RAIZ / "data" / "verificacion" / "reinicio_pendiente.json"
LOGS = [RAIZ / "data" / "logs" / f"vigilante.log{s}" for s in ("", ".1", ".2", ".3")]
LIMITE_PRUEBA = 80
CUENTA_ATRAS = 5
_MUTEX = None         # mutex global del vigilante mientras dura la preparación


def procesos(nombre):
    """Procesos de Python que ejecutan el script indicado (lanzador del venv y proceso real). Un argumento tiene que
    ser exactamente ese fichero, para no confundirlo con otro proceso que solo lo mencione, y nunca este proceso."""
    res, propio = [], os.getpid()
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            if p.pid != propio and (p.info["name"] or "").lower() in ("python.exe", "pythonw.exe") \
                    and any(Path(c).name.lower() == nombre for c in (p.info["cmdline"] or [])[1:3]):
                res.append(p)
        except psutil.Error:
            pass
    return res


def detener(nombre):
    ps = procesos(nombre)
    for p in ps:
        try:
            p.kill()
        except psutil.Error as e:
            print(f"  no se pudo detener {p.pid} ({e})")
    psutil.wait_procs(ps, timeout=5)
    quedan = [p.pid for p in procesos(nombre)]
    print(f"  {nombre}, detenidos {len(ps)} procesos, quedan {quedan}")
    return len(ps), quedan


def tomar_mutex():
    """Se queda con un asidero del mutex global del vigilante. Mientras exista, sus relanzamientos salen con código 3."""
    global _MUTEX
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = k32.OpenMutexW.restype = wintypes.HANDLE
    k32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    nombre = "Global\\GemeloTermicoVigilante"
    _MUTEX = k32.CreateMutexW(None, False, nombre)
    e1 = ctypes.get_last_error()
    if not _MUTEX:
        _MUTEX = k32.OpenMutexW(0x00100000, False, nombre)        # solo SYNCHRONIZE, basta para mantenerlo vivo
    if _MUTEX:
        print("  mutex del vigilante tomado, sus relanzamientos saldrán sin actuar hasta el reinicio")
        return True
    print(f"  no se pudo tomar el mutex del vigilante (errores {e1} y {ctypes.get_last_error()}), se usa la espera")
    return False


def segundo_de_relanzamiento():
    """Segundo del minuto en que la tarea relanza el vigilante, el más repetido en su registro (31 si no hay datos)."""
    segs = []
    for f in LOGS:
        if f.exists():
            segs += [int(m.group(1)) for m in re.finditer(r"^\d{4}-\d\d-\d\d \d\d:\d\d:(\d\d),\d{3} vigilante INFO inicio",
                                                            f.read_text(encoding="utf-8", errors="replace"), re.M)]
    segs = segs[-6:]
    return max(set(segs), key=segs.count) if segs else 31


def esperar_tras_relanzamiento(seg):
    """Espera hasta 3 s después del segundo de relanzamiento, quedan unos 55 s antes del siguiente."""
    objetivo = (seg + 3) % 60
    print(f"  la tarea relanza el vigilante en el segundo {seg} de cada minuto, se espera al segundo {objetivo}")
    while (datetime.now().second - objetivo) % 60 > 2:
        time.sleep(0.2)


def preparar():
    if not ctypes.windll.shell32.IsUserAnAdmin():
        sys.exit("Hace falta una consola de PowerShell abierta como administrador.")
    bat = psutil.sensors_battery()
    if bat is not None and not bat.power_plugged:
        sys.exit("Conecta el cargador antes de la prueba.")
    print(f"Límite actual por clase {potencia.leer_por_clase()}")
    print("Se detendrán el vigilante y el conector, se dejará el límite al 80 % y se reiniciará el equipo.")
    print("El reinicio CIERRA A LA FUERZA las aplicaciones abiertas, sin preguntar.")
    if input("Guarda tu trabajo, cierra lo que tengas abierto y escribe REINICIAR para seguir. ").strip() != "REINICIAR":
        sys.exit("Cancelado, no se ha tocado nada.")
    # La tarea del vigilante lo relanza cada minuto (en el segundo 31) y el relanzado devolvía el 100 % antes del reinicio
    # (24/11 17:01). Este proceso se queda con el mutex global del vigilante, así cualquier relanzamiento sale al momento
    # con "ya hay un vigilante en marcha" sin tocar el límite. El mutex desaparece con el reinicio o al salir el script.
    # Si el mutex no se puede abrir (el de SYSTEM negó el acceso a un administrador el 24/11, error 5), plan B, se espera
    # a que pase el segundo del minuto en que la tarea lo relanza y se hace todo en los segundos siguientes.
    if not tomar_mutex():
        seg = segundo_de_relanzamiento()
        esperar_tras_relanzamiento(seg)
    t_ini = time.monotonic()
    v, qv = detener("vigilante.py")      # primero el vigilante, que devolvería el 100 % al ver caer el conector
    c, qc = detener("conector.py")
    if qv or qc or v == 0:
        potencia.escribir_limite(100)
        sys.exit("No se encontró el vigilante o quedan procesos del gemelo en marcha, se deja el 100 % y se cancela la prueba. "
                 "El conector vuelve solo en un minuto.")
    lectura = potencia.escribir_limite(LIMITE_PRUEBA)
    clases = potencia.leer_por_clase()
    print(f"  límite escrito, lectura {lectura}, por clase {clases}")
    if any(x != (LIMITE_PRUEBA, LIMITE_PRUEBA) for x in clases):
        potencia.escribir_limite(100)
        sys.exit("El límite no quedó al 80 % en todas las clases, se deja el 100 % y se cancela la prueba.")
    PENDIENTE.parent.mkdir(parents=True, exist_ok=True)
    PENDIENTE.write_text(json.dumps({"ts": datetime.now().astimezone().isoformat(), "epoch": time.time(),
                                     "limite_antes_de_reiniciar": clases, "procesos_detenidos": {"vigilante": v, "conector": c}},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        for s in range(CUENTA_ATRAS, 0, -1):
            print(f"\r  reinicio en {s:2d} s, Ctrl+C para cancelar", end="", flush=True)
            time.sleep(1)
    except KeyboardInterrupt:
        potencia.escribir_limite(100)
        PENDIENTE.unlink(missing_ok=True)
        print(f"\nCancelado. Límite al 100 % {potencia.leer_por_clase()}. El conector y el vigilante vuelven solos en un minuto.")
        return
    tarde = not _MUTEX and time.monotonic() - t_ini > 40     # sin mutex, el siguiente relanzamiento estaría cerca
    if potencia.leer_limite() != (LIMITE_PRUEBA, LIMITE_PRUEBA) or tarde:
        potencia.escribir_limite(100)
        PENDIENTE.unlink(missing_ok=True)
        sys.exit("\nAlgo cambió el límite o la preparación tardó demasiado, se deja el 100 % y se cancela.")
    print("\n  reiniciando")
    subprocess.run(["shutdown", "/r", "/f", "/t", "0", "/c", "Prueba de reinicio del gemelo térmico (REQ-0080)"])


def restituciones_desde(t_arranque):
    """Líneas del vigilante posteriores al arranque del equipo."""
    patron = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) vigilante (\w+) (.*)$")
    inicios, restit = [], []
    for f in LOGS:
        if not f.exists():
            continue
        for linea in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = patron.match(linea)
            if not m:
                continue
            t = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp() + int(m.group(2)) / 1000
            if t < t_arranque:
                continue
            texto = m.group(4)
            if texto.startswith("inicio"):
                inicios.append(t)
            elif texto.startswith("límite restituido"):
                ev = re.search(r"\{.*\}", texto)
                try:
                    datos = ast.literal_eval(ev.group(0)) if ev else {}   # dict de Python escrito por el registro
                except Exception:
                    datos = {"texto": texto}
                restit.append((t, datos))
    return sorted(inicios), sorted(restit, key=lambda x: x[0])


def comprobar():
    if not PENDIENTE.exists():
        sys.exit("No hay una prueba preparada (falta data/verificacion/reinicio_pendiente.json).")
    prep = json.loads(PENDIENTE.read_text(encoding="utf-8"))
    t_arranque = psutil.boot_time()
    reiniciado = t_arranque > prep["epoch"]
    clases = potencia.leer_por_clase()
    if not reiniciado:
        _, despues = restituciones_desde(prep["epoch"])
        for t, d in despues:
            print(f"  {datetime.fromtimestamp(t):%H:%M:%S} el vigilante restituyó sin reinicio, {d.get('antes')} con motivo {d.get('motivo')}")
        sys.exit(f"El equipo no se ha reiniciado desde que se preparó la prueba ({prep['ts'][:19]}), último arranque "
                 f"{datetime.fromtimestamp(t_arranque):%d/%m %H:%M}. Límite actual {clases}. Hay que repetir el paso 1.")
    inicios, restit = restituciones_desde(max(t_arranque, prep["epoch"]))
    primera = restit[0] if restit else None
    res = {
        "preparada": prep["ts"],
        "arranque_equipo": datetime.fromtimestamp(t_arranque).astimezone().isoformat(),
        "reiniciado_despues_de_preparar": reiniciado,
        "limite_antes_de_reiniciar": prep["limite_antes_de_reiniciar"],
        "limite_ahora_por_clase": clases,
        "vigilante_inicio_s_desde_arranque": round(inicios[0] - t_arranque, 1) if inicios else None,
        "restitucion": None if primera is None else dict(s_desde_arranque=round(primera[0] - t_arranque, 1), **primera[1]),
        "restituciones_tras_arranque": len(restit),
    }
    antes = (primera[1].get("antes") or [None])[0] if primera else None
    res["veredicto"] = {"REQ-0080 arranque": bool(reiniciado and primera is not None and antes == LIMITE_PRUEBA
                                                   and "arranque" in str(primera[1].get("motivo", ""))
                                                   and all(x == (100, 100) for x in clases))}
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if not reiniciado:
        sys.exit("El equipo no se ha reiniciado desde que se preparó la prueba.")
    out = RAIZ / "docs" / "verificacion" / f"prueba_reinicio_{datetime.now():%Y%m%d_%H%M}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    PENDIENTE.unlink(missing_ok=True)
    print("guardado en", out)


if __name__ == "__main__":
    accion = sys.argv[1] if len(sys.argv) > 1 else ""
    if accion == "preparar":
        preparar()
    elif accion == "comprobar":
        comprobar()
    else:
        sys.exit(__doc__)
