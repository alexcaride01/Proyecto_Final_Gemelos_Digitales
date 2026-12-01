"""Simulador del activo PC1 (UD-11, gd-simulador, perfil sim de Docker Compose). Activo virtual con ventilador virtual.

Publica cada segundo las mismas señales que el conector, con src = "sim", a partir del circuito RC de MOD-001, la
política de turbo de la plataforma, la ley del límite medida el 24/11 (por debajo del 100 % no hay turbo y la
frecuencia queda en el L % de la base de 2400 MHz), el freno térmico del firmware a 94,5 °C y la curva del
controlador embebido para el ventilador. Así el resto del gemelo funciona igual con el activo real o con el virtual
sin cambiar nada (REQ-0070).

Actuadores virtuales (nunca llegan al equipo real)
- gd/pc1/sim/cmd/powerlimit, límite del procesador con la misma lista blanca que el conector (60 a 100, órdenes de
  menos de 10 s). Responde en gd/pc1/sim/cmd/powerlimit/resultado y realimenta PC1.CPU.powerlimit.command.feedback.
- gd/pc1/sim/cmd/fan, velocidad del ventilador virtual en % (0 a 100, o nulo para volver a la curva de fábrica). Las
  RPM efectivas son el máximo entre la curva de fábrica y la orden, de 1900 a 5400 RPM, de modo que el ventilador
  virtual nunca baja del mínimo de fábrica. Se publica en SIM.PC1.FAN1.command.
Configuración del escenario de demostración en gd/pc1/sim/config (retenido, REQ-0071)
  {"Ta": temperatura ambiente efectiva en °C, "carga": % de carga fija, "perfil": "variable" con "semilla",
   "degradacion": factor de la resistencia del disipador al aire (1 normal, 1,3 polvo o pasta degradada)}
Seguridad. No publica nada mientras el conector real emita latido, para que nunca se mezclen datos reales y simulados.
Uso. python src/simulador/servicio.py (contenedor gd-simulador, docker compose --profile sim up -d simulador)
"""
import json
import logging
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comun"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modelo"))
import gdbus  # noqa: E402
import rc  # noqa: E402

RPM_MIN, RPM_MAX = 1900.0, 5400.0
P_REPOSO, P_TURBO = 5.0, 42.0         # W con la carga de los ensayos, en reposo y al 100 % con turbo
F_TURBO, F_BASE = 3220.0, 2400.0
CONECTOR_VIVO_S = 5.0


def plan_variable(semilla, reposo=120):
    """Mismo perfil de unos 25 min que src/ensayos/ensayo_escalones.py (juego, compilación, pausas y carga larga)."""
    rnd = random.Random(semilla)
    plan = [("reposo", 0, reposo)]
    bloques = ["juego", "compilacion", "sostenida", "juego", "compilacion"]
    rnd.shuffle(bloques)
    for b in bloques:
        if b == "juego":
            t = 0
            while t < 180:
                d = rnd.randint(10, 25)
                plan.append(("juego", rnd.choice([40, 50, 55, 60, 65, 70, 80]), d))
                t += d
        elif b == "compilacion":
            for _ in range(3):
                plan.append(("compilacion", 100, rnd.randint(30, 90)))
                plan.append(("compilacion", 10, rnd.randint(10, 30)))
        else:
            plan.append(("sostenida", 100, 180))
        plan.append(("pausa", 0, rnd.randint(45, 90)))
    return plan


class Simulador:
    def __init__(self):
        self.p = rc.Parametros.cargar()
        self.cfg = {"Ta": self.p.Ta, "carga": 0, "perfil": None, "semilla": 1, "degradacion": 1.0}
        self.configurar(self.cfg)
        self.limite, self.fan_cmd = 100, None
        self.rpm = 2100.0
        self.pol = rc.PoliticaPotencia(self.p, P_REPOSO)
        self.fan = rc.CurvaVentilador(self.p)
        self.x = self.c.equilibrio_desde_chip(45.0, P_REPOSO)
        self.t_conector = None
        self.seq = {}
        self.t_perfil = None
        self.bus = gdbus.Servicio("simulador", "SIMULADOR", {
            "gd/pc1/sim/cmd/powerlimit": self.al_limite, "gd/pc1/sim/cmd/fan": self.al_fan,
            "gd/pc1/sim/config": self.al_config, "gd/pc1/latido/conector": self.al_latido_conector})

    def configurar(self, cfg):
        self.c = rc.Circuito(self.p.copia(Rha=self.p.Rha * float(cfg.get("degradacion", 1.0))))

    # ------------------------------------------------------------ entradas
    def al_latido_conector(self, tema, d):
        self.t_conector = None if d.get("estado") in ("caido", "parado") else time.monotonic()

    def al_config(self, tema, d):
        nuevo = dict(self.cfg)
        for k in ("Ta", "carga", "degradacion", "semilla"):
            if isinstance(d.get(k), (int, float)):
                nuevo[k] = float(d[k])
        if "perfil" in d:
            nuevo["perfil"] = d["perfil"] if d["perfil"] in ("variable", None) else None
            self.t_perfil = time.monotonic() if nuevo["perfil"] else None
        nuevo["carga"] = max(0.0, min(100.0, nuevo["carga"]))
        nuevo["degradacion"] = max(0.5, min(2.0, nuevo["degradacion"]))
        if nuevo["degradacion"] != self.cfg["degradacion"]:
            self.configurar(nuevo)
        self.cfg = nuevo
        logging.info("configuración del simulador %s", nuevo)

    def al_limite(self, tema, d):
        v, ts = d.get("v"), d.get("ts")
        motivo = ""
        if isinstance(v, bool) or not isinstance(v, (int, float)) or float(v) != int(v):
            motivo = "valor no entero"
        elif not 60 <= int(v) <= 100:
            motivo = "fuera de la lista blanca 60 a 100"
        else:
            try:
                edad = (datetime.now(timezone.utc) - datetime.fromisoformat(ts.replace("Z", "+00:00"))).total_seconds()
            except (AttributeError, ValueError):
                edad = 99
            if edad > 10:
                motivo = f"orden caducada ({edad:.1f} s)"
        ok = not motivo
        if ok:
            self.limite = int(v)
        self.bus.publicar("gd/pc1/sim/cmd/powerlimit/resultado", {"id": d.get("id"), "pedido": v, "aplicado": self.limite if ok else None,
                                                                 "ok": ok, "motivo": motivo, "ms": 0, "ts": gdbus.ahora_iso()})

    def al_fan(self, tema, d):
        v = d.get("v")
        if v is None:
            self.fan_cmd = None
        elif isinstance(v, (int, float)) and 0 <= v <= 100:
            self.fan_cmd = float(v)
        self.bus.publicar("gd/pc1/sim/cmd/fan/resultado", {"id": d.get("id"), "pedido": v, "aplicado": self.fan_cmd, "ts": gdbus.ahora_iso()})

    # ------------------------------------------------------------ física
    def carga_actual(self):
        if self.cfg["perfil"] == "variable" and self.t_perfil is not None:
            t = time.monotonic() - self.t_perfil
            for _, nivel, dur in plan_variable(int(self.cfg["semilla"])):
                if t < dur:
                    return float(nivel)
                t -= dur
            self.cfg["perfil"], self.t_perfil = None, None
        return float(self.cfg["carga"])

    def paso(self, dt=1.0):
        carga = self.carga_actual()
        dem = P_REPOSO + carga / 100.0 * (P_TURBO - P_REPOSO)
        if self.limite < 100:
            P = min(dem, self.p.PL1) * self.limite / 100.0
        else:
            P = dem if self.pol.media < self.p.PL1 else min(dem, self.p.PL1)
        frenando = self.x[0] >= self.p.T_lim - 0.5
        if frenando:
            P = min(P, max(P_REPOSO, (self.x[0] - self.x[1]) / self.p.Rjs))
        self.pol.actualizar(P, dt)
        rpm_ec = self.fan.siguiente(self.rpm, self.x[0], dt)
        rpm_cmd = RPM_MIN + (self.fan_cmd or 0.0) / 100.0 * (RPM_MAX - RPM_MIN) if self.fan_cmd is not None else 0.0
        objetivo = max(rpm_ec, rpm_cmd)
        self.rpm = float(np.clip(self.rpm + np.clip(objetivo - self.rpm, -60 * dt, 300 * dt), RPM_MIN, RPM_MAX))
        self.x = self.c.paso(self.x, P, self.rpm, float(self.cfg["Ta"]), dt)
        self.x[0] = min(self.x[0], self.p.T_lim + 0.5)
        # frecuencia de los núcleos de rendimiento
        if P > self.p.PL1 + 1:
            f = F_TURBO
        elif carga > 0:
            f = 1200 + (min(P, self.p.PL1) - P_REPOSO) / (self.p.PL1 - P_REPOSO) * (2330 - 1200)
        else:
            f = 900 + random.random() * 900
        if self.limite < 100:
            f = min(f, F_BASE * self.limite / 100.0)
        if frenando:
            f = min(f, 2415.0)
        return dict(T=self.x[0], P=P, f=max(800.0, f), rpm=self.rpm, carga=carga)

    # ------------------------------------------------------------ publicación
    def tag(self, t, v, ts):
        self.seq[t] = self.seq.get(t, 0) + 1
        m = {"t": t, "v": v, "q": 0, "k": 0, "ts": ts, "src": "sim", "seq": self.seq[t]}
        self.bus.cli.publish(f"gd/pc1/tag/{t}", json.dumps(m, ensure_ascii=False), qos=0, retain=True)

    def publicar(self, s, ciclo):
        ts = gdbus.ahora_iso()
        T = float(round(s["T"] + random.gauss(0, 0.3)))
        self.tag("PC1.CPU.temperature", T, ts)
        self.tag("PC1.CPU.temperature.max", T + random.choice([0.0, 1.0, 2.0]), ts)
        self.tag("PC1.CPU.tjmax.distance", 100.0 - T, ts)
        self.tag("PC1.CPU.power", round(s["P"] * (1 + random.gauss(0, 0.02)), 3), ts)
        self.tag("PC1.CPU.load", round(min(100.0, s["carga"] + (2 + random.random() * 3 if s["carga"] < 100 else 0)), 2), ts)
        self.tag("PC1.CPU.clock.pcore", round(s["f"], 3), ts)
        self.tag("PC1.GPU.load", round(random.random() * 3, 3), ts)
        if ciclo % 2 == 0:
            self.tag("PC1.FAN1.rpm", float(round(s["rpm"] / 100) * 100), ts)
        if ciclo % 5 == 0:
            self.tag("PC1.POWER.source", 1, ts)
            self.tag("PC1.POWER.mode", "eficiencia", ts)
            self.tag("PC1.CPU.powerlimit.command.feedback", float(self.limite), ts)
            self.tag("SIM.PC1.FAN1.command", self.fan_cmd, ts)
        self.bus.latido(ciclo, "simulando", Ta=self.cfg["Ta"], carga=s["carga"], degradacion=self.cfg["degradacion"],
                        limite=self.limite, ventilador=self.fan_cmd)

    def ejecutar(self):
        self.bus.arrancar()
        logging.info("simulador en marcha, modelo %s", self.p.version)
        ciclo, proximo, bloqueado = 0, time.monotonic(), False
        while not self.bus.parada.is_set():
            s = self.paso()
            conector = self.t_conector is not None and time.monotonic() - self.t_conector < CONECTOR_VIVO_S
            if conector:
                if not bloqueado:
                    logging.warning("el conector real está activo, el simulador no publica para no mezclar datos")
                    self.bus.alerta("aviso", "SIM-CONECTOR", "El conector real está activo, el simulador no publica datos")
                bloqueado = True
                self.bus.latido(ciclo, "en_pausa_conector_activo")
            else:
                bloqueado = False
                self.publicar(s, ciclo)
            ciclo += 1
            proximo += 1.0
            self.bus.parada.wait(max(0.0, proximo - time.monotonic()))
        self.bus.cerrar()


if __name__ == "__main__":
    gdbus.configurar_log("simulador")
    Simulador().ejecutar()
