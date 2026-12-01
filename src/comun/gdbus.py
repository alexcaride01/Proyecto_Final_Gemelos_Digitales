"""Utilidades comunes de los servicios del gemelo (bus MQTT, formato de tag y latido).

Funciona igual dentro de un contenedor (variables de entorno de config/.env y MQTT_HOST_INTERNO) y como proceso
nativo (lee config/.env). Las credenciales nunca se imprimen.
"""
import json
import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt

RAIZ = Path(__file__).resolve().parents[2]


def ahora_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def leer_env():
    env = {}
    f = RAIZ / "config" / ".env"
    if f.exists():
        for linea in f.read_text(encoding="utf-8").splitlines():
            if "=" in linea and not linea.startswith("#"):
                k, v = linea.split("=", 1)
                env[k.strip()] = v.strip()
    env.update({k: v for k, v in os.environ.items() if k.startswith(("MQTT_", "INFLUX_"))})
    return env


def configurar_log(nombre, fichero=None):
    manejadores = [logging.StreamHandler()]
    if fichero:
        from logging.handlers import RotatingFileHandler
        Path(fichero).parent.mkdir(parents=True, exist_ok=True)
        manejadores = [RotatingFileHandler(fichero, maxBytes=2_000_000, backupCount=3, encoding="utf-8")]
    logging.basicConfig(level=logging.INFO, format=f"%(asctime)s {nombre} %(levelname)s %(message)s", handlers=manejadores)


class Servicio:
    """Cliente MQTT de un servicio, con latido, publicación de tags y suscripciones con su función."""

    def __init__(self, nombre, usuario_env, suscripciones, env=None):
        self.nombre = nombre
        self.env = env or leer_env()
        self.suscripciones = suscripciones          # {tema: funcion(tema, dict)}
        self.parada = threading.Event()
        self.motivo_parada = ""
        self.seq = {}
        self.cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"gd-{nombre}")
        self.cli.username_pw_set(self.env[f"MQTT_USER_{usuario_env}"], self.env[f"MQTT_PASS_{usuario_env}"])
        self.cli.will_set(f"gd/pc1/latido/{nombre}", json.dumps({"ts": None, "seq": -1, "estado": "caido"}), qos=1)
        self.cli.reconnect_delay_set(1, 10)
        self.cli.on_connect = self._al_conectar
        self.cli.on_message = self._al_mensaje
        self.cli.on_disconnect = lambda c, u, f, rc, p=None: logging.warning("desconectado del bus (%s)", rc)
        host = self.env.get("MQTT_HOST_INTERNO") or self.env.get("MQTT_HOST", "127.0.0.1")
        self.cli.connect_async(host, int(self.env.get("MQTT_PORT", 1883)), keepalive=15)

    def _al_conectar(self, c, u, f, rc, p=None):
        logging.info("conectado al bus (%s)", rc)
        temas = list(self.suscripciones) + ["gd/pc1/sistema/parada", f"gd/pc1/sistema/parada/{self.nombre}"]
        c.subscribe([(t, 1) for t in temas])

    def _al_mensaje(self, c, u, m):
        if m.topic in ("gd/pc1/sistema/parada", f"gd/pc1/sistema/parada/{self.nombre}"):
            logging.info("orden de parada por %s", m.topic)
            try:
                self.motivo_parada = (json.loads(m.payload) or {}).get("motivo", "") if m.payload else ""
            except ValueError:
                self.motivo_parada = ""
            self.parada.set()
            return
        try:
            d = json.loads(m.payload) if m.payload else {}
        except ValueError:
            logging.warning("mensaje no válido en %s", m.topic)
            return
        for patron, f in self.suscripciones.items():
            if mqtt.topic_matches_sub(patron, m.topic):
                try:
                    f(m.topic, d)
                except Exception:
                    logging.exception("error al procesar %s", m.topic)

    def arrancar(self):
        self.cli.loop_start()

    def conectado(self):
        return self.cli.is_connected()

    def tag(self, t, v, ts=None, src="real", q=0, k=0, retenido=True):
        self.seq[t] = self.seq.get(t, 0) + 1
        m = {"t": t, "v": v, "q": q, "k": k, "ts": ts or ahora_iso(), "src": src, "seq": self.seq[t]}
        self.cli.publish(f"gd/pc1/gd/{t}", json.dumps(m, ensure_ascii=False), qos=0, retain=retenido)

    def publicar(self, tema, d, qos=1, retenido=False):
        self.cli.publish(tema, json.dumps(d, ensure_ascii=False), qos=qos, retain=retenido)

    def latido(self, seq, estado, **extra):
        self.publicar(f"gd/pc1/latido/{self.nombre}", {"ts": ahora_iso(), "seq": seq, "estado": estado, **extra}, qos=0)

    def alerta(self, nivel, codigo, texto, **extra):
        self.publicar("gd/pc1/alerta", {"ts": ahora_iso(), "origen": self.nombre, "nivel": nivel, "codigo": codigo,
                                        "texto": texto, **extra})

    def cerrar(self, estado="parado"):
        try:
            self.latido(-1, estado)
            time.sleep(0.2)
        finally:
            self.cli.loop_stop()
            self.cli.disconnect()
