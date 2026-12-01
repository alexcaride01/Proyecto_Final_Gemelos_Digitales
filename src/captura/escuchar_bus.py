"""Herramienta de comprobación. Escucha el bus durante N segundos y resume lo recibido por tag.

Uso. .venv\\Scripts\\python.exe src\\captura\\escuchar_bus.py [segundos]
"""
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import paho.mqtt.client as mqtt

RAIZ = Path(__file__).resolve().parents[2]
env = dict(l.split("=", 1) for l in (RAIZ / "config" / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
dur = float(sys.argv[1]) if len(sys.argv) > 1 else 20
datos = defaultdict(list)
latidos = []


def al_mensaje(c, u, msg):
    m = json.loads(msg.payload)
    if "/latido/" in msg.topic:
        latidos.append(m)
    elif not msg.retain:
        datos[m["t"]].append(m)


cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="gd-comprobacion")
cli.username_pw_set(env["MQTT_USER_IHM"], env["MQTT_PASS_IHM"])
cli.on_message = al_mensaje
cli.connect(env["MQTT_HOST"], int(env["MQTT_PORT"]))
cli.subscribe([("gd/pc1/tag/#", 0), ("gd/pc1/latido/#", 0)])
cli.loop_start()
time.sleep(dur)
cli.loop_stop()
print(f"latidos {len(latidos)} en {dur:.0f} s")
for t in sorted(datos):
    ms = datos[t]
    from datetime import datetime
    ts = [datetime.fromisoformat(m["ts"].replace("Z", "+00:00")).timestamp() for m in ms]
    per = (ts[-1] - ts[0]) / (len(ts) - 1) if len(ts) > 1 else float("nan")
    u = ms[-1]
    print(f"{t:40s} n={len(ms):3d} periodo={per:5.2f} s  ultimo v={u['v']} q={u['q']} k={u['k']} seq={u['seq']}")
