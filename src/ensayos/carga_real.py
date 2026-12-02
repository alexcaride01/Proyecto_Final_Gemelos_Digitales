"""Ensayo con una carga real de tamaño fijo, codificación de vídeo con ffmpeg y x264 (02/12/2026).

El A/B del 26/11 midió la pérdida de rendimiento con un generador sintético. Este ensayo usa una aplicación real, la
codificación de vídeo, uno de los usos del CONOPS (renderizado), y mide el tiempo que tarda en terminar la misma tarea,
que es como lo nota el usuario.

Tarea fija, en este orden.
  render       una codificación larga de --fotogramas fotogramas 1080p (carga sostenida, como un renderizado)
  rafaga_1..n  --rafagas codificaciones cortas de --fotogramas-rafaga fotogramas con 20 s de descanso entre ellas
               (carga a ráfagas, como compilar y probar)
El vídeo de origen es sintético (testsrc2 con ruido para que cueste como un vídeo real) y el resultado se descarta, así
que no se escribe nada en disco. ffmpeg se excluye de EcoQoS para que Windows no lo confine a los núcleos de eficiencia.

Fases en el bus (GD.PC1.ensayo.fase) y en data/ensayos/real_<etiqueta>_<sello>_fases.csv con las columnas trabajo
(fotogramas codificados) y segundos_tarea (tiempo acumulado de codificación), compatibles con prueba_bucle_cerrado.py.
Corte de seguridad igual que ensayo_escalones.py (temperatura sostenida o sin datos, se para ffmpeg).
Uso. .venv\\Scripts\\python.exe src\\ensayos\\carga_real.py [--etiqueta X] [--fotogramas 4500] [--rafagas 6]
"""
import argparse
import csv
import ctypes
import json
import shutil
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

import ensayo_escalones as E

RAIZ = Path(__file__).resolve().parents[2]
ORIGEN = "testsrc2=size=1920x1080:rate=30,noise=alls=25:allf=t+u"


def excluir_ecoqos(proc):
    """Exclusión de EcoQoS del proceso hijo (ProcessPowerThrottling, como sin_ecoqos para el propio proceso)."""
    class PPT(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
    k32 = ctypes.WinDLL("kernel32")
    k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    p = PPT(1, 1, 0)
    return bool(k32.SetProcessInformation(wintypes.HANDLE(int(proc._handle)), 4, ctypes.byref(p), ctypes.sizeof(p)))


def orden_ffmpeg(fotogramas):
    return [shutil.which("ffmpeg") or "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "lavfi", "-i", ORIGEN,
            "-frames:v", str(int(fotogramas)), "-c:v", "libx264", "-preset", "medium", "-f", "null", "-"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--etiqueta", default="")
    ap.add_argument("--fotogramas", type=int, default=4500, help="fotogramas de la codificación larga")
    ap.add_argument("--fotogramas-rafaga", type=int, default=450)
    ap.add_argument("--rafagas", type=int, default=6)
    ap.add_argument("--reposo", type=float, default=60)
    ap.add_argument("--enfriamiento", type=float, default=120)
    ap.add_argument("--t-corte", type=float, default=E.T_CORTE)
    ap.add_argument("--corte-sostenido", type=float, default=10.0)
    a = ap.parse_args()

    import paho.mqtt.client as mqtt
    env = dict(l.split("=", 1) for l in (RAIZ / "config" / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
    estado = {"T": None, "t": time.monotonic()}

    def al_mensaje(c, u, m):
        d = json.loads(m.payload)
        if d.get("v") is not None:
            estado["T"], estado["t"] = float(d["v"]), time.monotonic()

    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="gd-ensayo-real")
    cli.username_pw_set(env["MQTT_USER_SIMULADOR"], env["MQTT_PASS_SIMULADOR"])
    cli.on_message = al_mensaje
    cli.connect(env["MQTT_HOST"], int(env["MQTT_PORT"]))
    cli.subscribe("gd/pc1/tag/PC1.CPU.temperature")
    cli.loop_start()

    sello = time.strftime("%Y%m%d_%H%M")
    out = RAIZ / "data" / "ensayos" / f"real{('_' + a.etiqueta) if a.etiqueta else ''}_{sello}_fases.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerow(["ts_utc", "fase", "trabajo", "segundos_tarea"])
    acum = {"fotogramas": 0, "segundos": 0.0, "seq": 0}

    def marcar(fase):
        acum["seq"] += 1
        m = {"t": "GD.PC1.ensayo.fase", "v": fase, "q": 0, "k": 0, "ts": E.ahora_iso(), "src": "real", "seq": acum["seq"]}
        cli.publish("gd/pc1/gd/GD.PC1.ensayo.fase", json.dumps(m), qos=1, retain=True)
        with open(out, "a", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow([m["ts"], fase, acum["fotogramas"], round(acum["segundos"], 2)])
        print(f"{m['ts']}  fase {fase}", flush=True)

    def esperar(segundos):
        fin = time.monotonic() + segundos
        while time.monotonic() < fin:
            time.sleep(1)

    def codificar(fase, fotogramas):
        """Devuelve False si salta el corte de seguridad."""
        marcar(fase)
        t0 = time.perf_counter()
        proc = subprocess.Popen(orden_ffmpeg(fotogramas), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        excluir_ecoqos(proc)
        caliente = 0
        while proc.poll() is None:
            time.sleep(1)
            T = estado["T"]
            caliente = caliente + 1 if (T is not None and T >= a.t_corte) else 0
            if caliente > a.corte_sostenido or time.monotonic() - estado["t"] > 10:
                proc.terminate()
                proc.wait(10)
                marcar("corte_seguridad_" + ("temperatura" if caliente > a.corte_sostenido else "sin_datos"))
                return False
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg terminó con el código {proc.returncode}, {proc.stderr.read().decode(errors='replace')[:300]}")
        dt = time.perf_counter() - t0
        acum["fotogramas"] += fotogramas
        acum["segundos"] += dt
        print(f"  {fase} {fotogramas} fotogramas en {dt:.1f} s ({fotogramas / dt:.1f} por segundo)", flush=True)
        return True

    print(f"Equipo despierto durante el ensayo {E.mantener_despierto()}", flush=True)
    print(f"Ensayo con carga real {a.etiqueta}, codificación x264 de {a.fotogramas} fotogramas y {a.rafagas} ráfagas de "
          f"{a.fotogramas_rafaga}. EcoQoS excluido {E.sin_ecoqos()}", flush=True)
    print(f"Corte de seguridad a {a.t_corte} °C durante {a.corte_sostenido} s", flush=True)
    try:
        marcar("reposo")
        esperar(a.reposo)
        ok = codificar("render", a.fotogramas)
        for i in range(1, a.rafagas + 1):
            if not ok:
                break
            marcar(f"enfriamiento_entre_{i}")
            esperar(20)
            ok = codificar(f"rafaga_{i}", a.fotogramas_rafaga)
        marcar("enfriamiento")
        esperar(a.enfriamiento)
        marcar("fin")
        print(f"Tarea completa {ok}, {acum['fotogramas']} fotogramas en {acum['segundos']:.1f} s de codificación", flush=True)
    finally:
        cli.loop_stop()
        print("Fases guardadas en", out, flush=True)


if __name__ == "__main__":
    main()
