"""Servicio de escenarios (UD-10, gd-escenarios). Responde a la pregunta de qué pasaría si (REQ-0040).

Mantiene un predictor de MOD-001 sincronizado con la telemetría, igual que el servicio del modelo, y atiende las
peticiones que llegan por gd/pc1/escenario/peticion con {"id", "tipo", "valor"}.
  tipo "mantener"   la carga actual se mantiene 10 min con el límite actual.
  tipo "limite"     se aplica ahora el límite indicado en valor (60 a 100 %) y se mantiene la carga.
  tipo "rpm"        el ventilador gira un valor % más rápido que su curva (15 % por defecto), con el tope de 5400 RPM.
                    El ventilador real no se puede mover, de modo que el resultado se marca como simulado.
La respuesta sale en gd/pc1/escenario/resultado con la trayectoria cada 5 s, la temperatura máxima, el tiempo por
encima de la objetivo, si el firmware llegaría a frenar y el tiempo de cálculo, que debe ser menor de 5 s.
Uso. python src/escenarios/servicio.py (en el contenedor gd-escenarios)
"""
import copy
import logging
import threading
import math
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comun"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modelo"))
import gdbus  # noqa: E402
import rc  # noqa: E402

HORIZONTE = 600
PASO_SALIDA = 5
RPM_MAX = 5400.0
ENTRADAS = {"PC1.CPU.temperature": "T", "PC1.CPU.power": "P", "PC1.FAN1.rpm": "rpm", "PC1.GPU.load": "gpu", "PC1.CPU.load": "carga",
            "PC1.CPU.powerlimit.command.feedback": "limite"}


def epoch(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


class Escenarios:
    def __init__(self):
        self.p = rc.Parametros.cargar()
        self.T_obj = 90.0
        self.pr = rc.Predictor(self.p, T_obj=self.T_obj)
        self.ult, self.ts_proc, self.t_ant, self.src = {}, None, None, "real"
        self.peticiones = []
        self.aviso = threading.Event()      # se activa con cada petición, así el bucle no despierta sin motivo
        self.bus = gdbus.Servicio("escenarios", "ESCENARIOS", {
            "gd/pc1/tag/+": self.al_tag, "gd/pc1/cmd/powerlimit": self.al_orden,
            "gd/pc1/escenario/peticion": self.al_peticion, "gd/pc1/config": self.al_config})

    def al_config(self, tema, d):
        v = (d.get("control") or {}).get("T_obj")
        if isinstance(v, (int, float)):
            self.T_obj = float(v)

    def al_orden(self, tema, d):
        if isinstance(d.get("v"), (int, float)):
            self.pr.orden(float(d["v"]))

    def al_peticion(self, tema, d):
        self.peticiones.append(dict(d, recibida=time.perf_counter()))
        self.aviso.set()

    def al_tag(self, tema, d):
        n = ENTRADAS.get(d.get("t"))
        if n is None or d.get("v") is None:
            return
        self.ult[n] = (float(d["v"]), d["ts"], d.get("q", 0))
        self.src = d.get("src", "real")
        if n == "limite":
            self.pr.realimentacion(float(d["v"]))
        if n in ("T", "P") and "T" in self.ult and "P" in self.ult and self.ult["T"][1] == self.ult["P"][1] != self.ts_proc:
            self.ts_proc = self.ult["T"][1]
            T, P = self.ult["T"][0], self.ult["P"][0]
            rpm = self.ult.get("rpm", (2600.0,))[0]
            ahora = epoch(self.ts_proc)
            dt = 1.0 if self.t_ant is None else ahora - self.t_ant
            if dt > 10 or dt <= 0:
                L = self.pr.L_ef
                self.pr = rc.Predictor(self.p, T_obj=self.T_obj)
                self.pr.realimentacion(L)
                dt = 1.0
            self.t_ant = ahora
            if not (self.ult["T"][2] or self.ult["P"][2]):
                self.pr.actualizar(T, P, rpm, dt, gpu=self.ult.get("gpu", (0.0,))[0], carga=self.ult.get("carga", (None,))[0])

    def calcular(self, d):
        t0 = time.perf_counter()
        tipo, valor = d.get("tipo", "mantener"), d.get("valor")
        if self.pr.obs is None:
            return dict(id=d.get("id"), ok=False, motivo="todavía no hay datos de telemetría")
        pr = copy.deepcopy(self.pr)
        pr.horizonte, pr.T_obj = HORIZONTE, self.T_obj
        L_hip, simulado = None, False
        if tipo == "limite":
            if not isinstance(valor, (int, float)) or not 60 <= valor <= 100:
                return dict(id=d.get("id"), ok=False, motivo="el límite debe estar entre 60 y 100 %")
            L_hip = float(valor)
        elif tipo == "rpm":
            f = 1 + (15.0 if valor is None else float(valor)) / 100
            p2 = pr.p.copia(fan_rpm=[min(RPM_MAX, x * f) for x in pr.p.fan_rpm])
            pr.fan = rc.CurvaVentilador(p2)
            P, rpm = pr.ultimo
            pr.ultimo = (P, min(RPM_MAX, rpm * f))
            simulado = True
        elif tipo != "mantener":
            return dict(id=d.get("id"), ok=False, motivo=f"tipo de escenario desconocido {tipo}")
        r = pr.prever(guardar_trayectoria=True, limite_hipotetico=L_hip)
        tray = r.trayectoria
        ms = round((time.perf_counter() - t0) * 1000, 1)
        return dict(id=d.get("id"), ok=True, tipo=tipo, valor=valor, simulado=simulado, src=self.src,
                    T_obj=self.T_obj, paso_s=PASO_SALIDA, t=list(range(0, HORIZONTE + 1, PASO_SALIDA)),
                    T=[round(float(x), 2) for x in tray[::PASO_SALIDA]], T_max=round(float(tray.max()), 2),
                    s_sobre_objetivo=int((tray[1:] >= self.T_obj).sum()), freno_firmware=bool(tray.max() >= self.p.T_lim - 0.5),
                    t_objetivo=None if math.isinf(r.t_objetivo) else r.t_objetivo, ms_calculo=ms,
                    ms_total=round((time.perf_counter() - d["recibida"]) * 1000, 1),
                    nota="Resultado simulado, el ventilador real no se puede mover" if simulado else "")

    def ejecutar(self):
        self.bus.arrancar()
        logging.info("escenarios en marcha, modelo %s", self.p.version)
        ciclo = 0
        while not self.bus.parada.is_set():
            self.aviso.wait(1.0)
            self.aviso.clear()
            while self.peticiones:
                d = self.peticiones.pop(0)
                try:
                    res = self.calcular(d)
                except Exception as e:
                    logging.exception("error en el escenario %s", d)
                    res = dict(id=d.get("id"), ok=False, motivo=str(e))
                self.bus.publicar("gd/pc1/escenario/resultado", res)
                logging.info("escenario %s %s, %s ms", d.get("tipo"), d.get("valor"), res.get("ms_total"))
            self.bus.latido(ciclo, "activo" if self.pr.obs is not None else "sin_datos")
            ciclo += 1
        self.bus.cerrar()


if __name__ == "__main__":
    gdbus.configurar_log("escenarios")
    Escenarios().ejecutar()
