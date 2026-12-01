"""Registrador del gemelo digital (UD-05).

Se suscribe a las señales del bus, guarda cada mensaje primero en el lago de datos (un fichero JSONL por día UTC,
comprimido al cerrar el día) y después en el historian InfluxDB. Sigue la regla de la guía de almacenar todo lo que
llega antes de procesarlo (REQ-0090, REQ-0091).
"""
import gzip
import json
import logging
import os
import shutil
import signal
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import WriteOptions

LAGO = Path(os.environ.get("LAGO_DIR", "/lago"))
TEMAS = [("gd/pc1/tag/#", 0), ("gd/pc1/gd/#", 0), ("gd/pc1/reenvio", 1), ("gd/pc1/latido/#", 0), ("gd/pc1/alerta", 1),
         ("gd/pc1/evento/#", 1)]           # alertas y eventos también quedan en el lago (registro central, REQ-0084)
logging.basicConfig(level=logging.INFO, format="%(asctime)s registrador %(levelname)s %(message)s")
log = logging.getLogger()


class Lago:
    def __init__(self, carpeta):
        self.carpeta = carpeta
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.dia = None
        self.f = None
        self.comprimir_antiguos()

    def comprimir_antiguos(self):
        hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        for p in self.carpeta.glob("*.jsonl"):
            if p.stem < hoy:
                with open(p, "rb") as a, gzip.open(str(p) + ".gz", "wb") as b:
                    shutil.copyfileobj(a, b)
                p.unlink()
                log.info("lago comprimido %s", p.name)

    def escribir(self, linea):
        dia = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if dia != self.dia:
            if self.f:
                self.f.close()
                self.comprimir_antiguos()
            self.dia = dia
            self.f = open(self.carpeta / f"{dia}.jsonl", "a", encoding="utf-8", buffering=1)
        self.f.write(linea + "\n")


def a_punto(m):
    """Convierte un mensaje de señal al formato del historian."""
    p = Point("tag").tag("t", m["t"]).tag("src", m.get("src", "real"))
    v = m.get("v")
    if isinstance(v, bool):
        p = p.field("v", float(v))
    elif isinstance(v, (int, float)):
        p = p.field("v", float(v))
    elif v is not None:
        p = p.field("v_txt", str(v))
    p = p.field("q", int(m.get("q", 0))).field("k", int(m.get("k", 0))).field("seq", int(m.get("seq", 0)))
    return p.time(m["ts"], WritePrecision.MS)


def main():
    lago = Lago(LAGO)
    influx = InfluxDBClient(url=os.environ["INFLUX_URL_INTERNA"], token=os.environ["INFLUX_TOKEN"], org=os.environ["INFLUX_ORG"])
    escritor = influx.write_api(write_options=WriteOptions(batch_size=200, flush_interval=2000))
    bucket = os.environ["INFLUX_BUCKET"]
    contador = {"msg": 0, "err": 0}

    def al_conectar(c, ud, flags, rc, props=None):
        log.info("conectado al bus (rc=%s)", rc)
        c.subscribe(TEMAS)

    def al_mensaje(c, ud, msg):
        recibido = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        try:
            texto = msg.payload.decode("utf-8")
            lago.escribir(json.dumps({"tema": msg.topic, "rx": recibido, "m": json.loads(texto)}, ensure_ascii=False))
            m = json.loads(texto)
            if msg.topic == "gd/pc1/reenvio":
                for item in m.get("mensajes", []):
                    escritor.write(bucket=bucket, record=a_punto(item))
            elif "/tag/" in msg.topic or "/gd/" in msg.topic:
                escritor.write(bucket=bucket, record=a_punto(m))
            contador["msg"] += 1
        except Exception as e:  # un mensaje defectuoso no detiene el registro
            contador["err"] += 1
            log.warning("mensaje no procesado en %s, %s", msg.topic, e)

    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="gd-registrador")
    cli.username_pw_set(os.environ["MQTT_USER_REGISTRADOR"], os.environ["MQTT_PASS_REGISTRADOR"])
    cli.on_connect = al_conectar
    cli.on_message = al_mensaje
    cli.reconnect_delay_set(1, 30)
    cli.will_set("gd/pc1/latido/registrador", json.dumps({"ts": None, "seq": -1, "estado": "caido"}), qos=1)
    while True:
        try:
            cli.connect(os.environ.get("MQTT_HOST_INTERNO", "mosquitto"), 1883, keepalive=30)
            break
        except OSError:
            log.info("esperando al bus")
            time.sleep(2)
    parar = {"si": False}
    signal.signal(signal.SIGTERM, lambda *a: parar.update(si=True))
    cli.loop_start()
    ultimo = time.time()
    seq = 0
    while not parar["si"]:
        time.sleep(1)
        seq += 1
        ahora = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        cli.publish("gd/pc1/latido/registrador", json.dumps({"ts": ahora, "seq": seq, "estado": "activo",
                                                             "mensajes": contador["msg"], "errores": contador["err"]}), qos=0)
        if time.time() - ultimo >= 60:
            log.info("mensajes registrados %d, errores %d", contador["msg"], contador["err"])
            ultimo = time.time()
    cli.publish("gd/pc1/latido/registrador", json.dumps({"ts": None, "seq": -1, "estado": "parado"}), qos=1)
    time.sleep(0.3)
    cli.loop_stop()
    escritor.close()
    influx.close()


if __name__ == "__main__":
    main()
