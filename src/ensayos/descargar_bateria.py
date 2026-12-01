"""Descarga la batería con una carga moderada de CPU para preparar el ensayo V2 (batería cargando).

Solo funciona con el cargador desconectado. Para cuando la batería llega al porcentaje objetivo, si se conecta el
cargador o si la temperatura del paquete se mantiene 10 s en 95 °C o más (la lee del bus, como los ensayos).
Marca la fase GD.PC1.ensayo.fase como "descarga_bateria" para que estos datos se excluyan de la validación.
Uso. .venv\\Scripts\\python.exe src\\ensayos\\descargar_bateria.py [--objetivo 72] [--nivel 60]
"""
import argparse
import json
import multiprocessing as mp
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ensayo_escalones as EE  # noqa: E402


def bateria():
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "$b = Get-CimInstance Win32_Battery; \"$($b.EstimatedChargeRemaining) $($b.BatteryStatus)\""],
                       capture_output=True, text=True)
    pct, estado = r.stdout.split()
    return int(pct), int(estado)   # estado 1, descargando


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--objetivo", type=int, default=72)
    ap.add_argument("--nivel", type=int, default=60)
    a = ap.parse_args()
    pct, estado = bateria()
    if estado != 1:
        print("el cargador está conectado, no se descarga")
        return
    import paho.mqtt.client as mqtt
    env = dict(l.split("=", 1) for l in (EE.RAIZ / "config" / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
    est = {"T": None, "t": time.monotonic()}

    def al_mensaje(c, u, m):
        d = json.loads(m.payload)
        if d.get("v") is not None:
            est["T"], est["t"] = float(d["v"]), time.monotonic()
    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="gd-descarga")
    cli.username_pw_set(env["MQTT_USER_SIMULADOR"], env["MQTT_PASS_SIMULADOR"])
    cli.on_message = al_mensaje
    cli.connect(env["MQTT_HOST"], int(env["MQTT_PORT"]))
    cli.subscribe("gd/pc1/tag/PC1.CPU.temperature")
    cli.loop_start()

    def marcar(fase):
        m = {"t": "GD.PC1.ensayo.fase", "v": fase, "q": 0, "k": 0, "ts": EE.ahora_iso(), "src": "real", "seq": 0}
        cli.publish("gd/pc1/gd/GD.PC1.ensayo.fase", json.dumps(m), qos=1, retain=True)
    print(f"equipo despierto {EE.mantener_despierto()}", flush=True)
    print(f"descarga desde {pct} % hasta {a.objetivo} % con carga del {a.nivel} %. EcoQoS excluido {EE.sin_ecoqos()}", flush=True)
    nivel, activo = mp.Value("i", a.nivel), mp.Value("b", True)
    procs = [mp.Process(target=EE.trabajador, args=(nivel, activo), daemon=True) for _ in range(mp.cpu_count())]
    for p in procs:
        p.start()
    marcar("descarga_bateria")
    caliente, t0, motivo = 0, time.monotonic(), ""
    try:
        while True:
            time.sleep(5)
            T = est["T"]
            caliente = caliente + 5 if (T is not None and T >= 95) else 0
            if caliente >= 10 or time.monotonic() - est["t"] > 30:
                motivo = "temperatura" if caliente >= 10 else "sin datos de temperatura"
                break
            pct, estado = bateria()
            if estado != 1:
                motivo = "cargador conectado"
                break
            if pct <= a.objetivo:
                motivo = "objetivo alcanzado"
                break
            if int(time.monotonic() - t0) % 120 < 5:
                print(f"  {int(time.monotonic() - t0) // 60} min, batería {pct} %, T={T}", flush=True)
    finally:
        nivel.value = 0
        activo.value = False
        for p in procs:
            p.terminate()
        marcar("fin_descarga")
        cli.loop_stop()
        print(f"fin, {motivo}, batería {bateria()[0]} %", flush=True)


if __name__ == "__main__":
    mp.freeze_support()
    main()
