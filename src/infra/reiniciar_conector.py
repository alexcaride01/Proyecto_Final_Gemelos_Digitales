"""Reinicia el conector sin permisos de administrador.

Publica la orden de parada ordenada en el bus, espera a que el conector deje de emitir su latido y vuelve a lanzar
la tarea programada. Uso. .venv\\Scripts\\python.exe src\\infra\\reiniciar_conector.py
"""
import json
import subprocess
import time
from pathlib import Path

import paho.mqtt.client as mqtt

RAIZ = Path(__file__).resolve().parents[2]
env = dict(l.split("=", 1) for l in (RAIZ / "config" / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
ultimo = {"t": time.time(), "estado": None}


def al_mensaje(c, u, m):
    d = json.loads(m.payload)
    ultimo["t"], ultimo["estado"] = time.time(), d.get("estado")


cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="gd-reinicio")
cli.username_pw_set(env["MQTT_USER_IHM"], env["MQTT_PASS_IHM"])
cli.on_message = al_mensaje
cli.connect(env["MQTT_HOST"], int(env["MQTT_PORT"]))
cli.subscribe("gd/pc1/latido/conector")
cli.loop_start()
cli.publish("gd/pc1/sistema/parada/conector", json.dumps({"motivo": "reinicio"}), qos=1)
inicio = time.time()
while time.time() - inicio < 20 and not (ultimo["estado"] == "parado" or time.time() - ultimo["t"] > 4):
    time.sleep(0.5)
print("conector parado" if ultimo["estado"] == "parado" or time.time() - ultimo["t"] > 4 else "el conector no respondió a la parada")
cli.loop_stop()
time.sleep(2)
r = subprocess.run(["powershell", "-NoProfile", "-Command", "Start-ScheduledTask -TaskName GemeloTermico-Conector"], capture_output=True, text=True)
print("tarea lanzada" if r.returncode == 0 else f"error al lanzar la tarea, {r.stderr.strip()}")
