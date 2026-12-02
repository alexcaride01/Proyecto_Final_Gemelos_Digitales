"""Servicio del modelo térmico (UD-06, gd-modelo).

Escucha la telemetría del conector y, cada vez que llega una muestra nueva de temperatura y potencia, actualiza el
predictor de MOD-001 y publica en gd/pc1/gd/ las cantidades de interés.

  GD.PC1.temperature.forecast30 y forecast60   temperatura prevista a 30 y 60 s (°C, REQ-0020)
  GD.PC1.temperature.timetotarget              s hasta la temperatura objetivo sin freno, nulo si no llega en 60 s (REQ-0023)
  GD.PC1.temperature.forecast30.subir          máximo previsto en los 30 s siguientes si ahora se subiera el límite un
                                               escalón, sin el freno del firmware (lo usa el control para no subir si el
                                               turbo volvería a calentar el chip, prueba bc3)
  GD.PC1.temperature.max30.limites             pico previsto en los 30 s siguientes con cada límite de la tabla
                                               (100, 99, 90, 80, 70 y 60), para la estrategia predictiva del control
  GD.PC1.temperature.forecast30.ventilador     temperatura prevista a 30 s si el ventilador fuera ya a 5400 RPM (resultado
                                               simulado, el control lo usa con el simulador para elegir actuador)
  GD.PC1.temperature.throttling                1 si la trayectoria sin freno llegaría al freno del firmware
  GD.PC1.model.estado                          ok, aviso, alarma o sin_datos (rangos de la ficha MOD-001)
  GD.PC1.model.mae30                           error medio a 30 s de los últimos 10 min, sin los cambios de carga
  GD.PC1.model.ta y GD.PC1.model.turbo         temperatura ambiente efectiva estimada y estado del presupuesto de turbo

Conoce las órdenes de límite (gd/pc1/cmd/powerlimit) y el límite aplicado para proyectar la potencia.
Uso. python src/modelo/servicio.py (en el contenedor gd-modelo)
"""
import collections
import logging
import math
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comun"))
import gdbus  # noqa: E402
import rc  # noqa: E402

T_OBJ, ESCALON = 90.0, 10.0
RANGO_VALIDADO = {"T": (39, 95.5), "P": (2, 47.5), "rpm": (1900, 4100)}
ENTRADAS = {"PC1.CPU.temperature": "T", "PC1.CPU.power": "P", "PC1.FAN1.rpm": "rpm", "PC1.CPU.load": "carga", "PC1.GPU.load": "gpu",
            "PC1.CPU.powerlimit.command.feedback": "limite"}


def epoch(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


class ServicioModelo:
    def __init__(self):
        self.p = rc.Parametros.cargar()
        self.pr = rc.Predictor(self.p, T_obj=T_OBJ)
        self.fantasma = rc.Fantasma(self.p)     # temperatura que habría sin el gemelo (cuadro de mando, 25/11)
        self.ult = {}                 # nombre, (valor, ts, q, recibido en monotonic)
        self.ts_procesado = None
        self.t_anterior = None
        self.ciclo = 0
        self.pendientes = collections.deque()   # (epoch emisión, T30, carga media, desviación máxima de carga)
        self.errores = collections.deque()      # (epoch, error absoluto)
        self.carga5 = collections.deque(maxlen=5)
        self.estado = "sin_datos"
        self.bus = gdbus.Servicio("modelo", "MODELO", {
            "gd/pc1/tag/+": self.al_tag,
            "gd/pc1/cmd/powerlimit": self.al_orden,
            "gd/pc1/sim/cmd/powerlimit": self.al_orden,
        })

    def al_orden(self, tema, d):
        if isinstance(d.get("v"), (int, float)):
            self.pr.orden(float(d["v"]))

    def al_tag(self, tema, d):
        if d.get("t") == "SIM.PC1.FAN1.command":      # ventilador virtual del simulador
            v = d.get("v")
            self.pr.fan_minimo = None if v is None else 1900.0 + float(v) / 100 * 3500.0
            return
        nombre = ENTRADAS.get(d.get("t"))
        if nombre is None or d.get("v") is None:
            return
        self.ult[nombre] = (float(d["v"]), d["ts"], d.get("q", 0), time.monotonic(), d.get("src", "real"))
        if nombre == "limite":
            self.pr.realimentacion(float(d["v"]))
        if nombre in ("T", "P") and "T" in self.ult and "P" in self.ult and self.ult["T"][1] == self.ult["P"][1] \
                and self.ult["T"][1] != self.ts_procesado:
            self.ts_procesado = self.ult["T"][1]
            self.paso()

    def paso(self):
        T, ts, qT, _, src = self.ult["T"]
        P, qP = self.ult["P"][0], self.ult["P"][2]
        rpm = self.ult.get("rpm", (2600.0, ts, 1, 0, src))[0]
        ahora = epoch(ts)
        dt = 1.0 if self.t_anterior is None else ahora - self.t_anterior
        if qT or qP:
            return
        if dt > 10 or dt <= 0:            # hueco largo, el observador vuelve a empezar
            logging.info("hueco de %.0f s en los datos, se reinicia el predictor", dt)
            L = self.pr.L_ef
            self.pr = rc.Predictor(self.p, T_obj=T_OBJ)
            self.pr.realimentacion(L)
            self.fantasma = rc.Fantasma(self.p)
            self.pendientes.clear()
            dt = 1.0
        self.t_anterior = ahora
        t0 = time.perf_counter()
        gpu = self.ult.get("gpu", (0.0,))[0]           # carga de la gráfica integrada (v1.2, k_gpu)
        carga = self.ult.get("carga", (None,))[0]       # carga de CPU para escalar la demanda recordada (v1.2)
        self.pr.actualizar(T, P, rpm, dt, gpu=gpu, carga=carga)
        r = self.pr.prever()
        L_actual = self.pr.L_pend if self.pr.L_pend is not None else self.pr.L_ef
        # pico si el control subiera al siguiente escalón de la tabla común (rc.ESCALONES_LIMITE, 26/11)
        r_sub = self.pr.prever(limite_hipotetico=rc.escalon_arriba(L_actual)) if L_actual < 100 else r
        # pico previsto a 30 s con cada límite de la tabla, para la estrategia predictiva del control (02/12). Solo
        # cuando sirve (límite puesto o pico cerca del umbral) y con un horizonte de 30 s, para no cargar el contenedor
        picos = None
        if L_actual < 100 or max(r.T30, r.Tmax30) >= T_OBJ - 12:
            picos, h = {}, self.pr.horizonte
            self.pr.horizonte = 30
            try:
                for Lc in rc.ESCALONES_LIMITE:
                    rr = self.pr.prever(limite_hipotetico=None if Lc == L_actual else Lc)
                    picos[str(int(Lc))] = round(max(rr.T30, rr.Tmax30), 2)
            finally:
                self.pr.horizonte = h
        fan_ant, self.pr.fan_minimo = self.pr.fan_minimo, 5400.0
        r_fan = self.pr.prever()                       # con el ventilador al máximo, para elegir actuador
        self.pr.fan_minimo = fan_ant
        Tg = self.fantasma.actualizar(self.pr, T, P, dt)
        ms = (time.perf_counter() - t0) * 1000
        self.vigilar_error(ahora, T, r.T30)
        fuera = any(not (lo <= v <= hi) for v, (lo, hi) in ((T, RANGO_VALIDADO["T"]), (P, RANGO_VALIDADO["P"]),
                                                              (rpm, RANGO_VALIDADO["rpm"])))
        mae = self.mae()
        if mae is not None and mae > 5:
            self.estado = "alarma"
        elif fuera or (mae is not None and mae > 3):
            self.estado = "aviso"
        else:
            self.estado = "ok"
        k = 0 if self.estado in ("ok", "aviso") else 30
        b = self.bus
        b.tag("GD.PC1.temperature.forecast30", round(r.T30, 2), ts, src, k=k)
        b.tag("GD.PC1.temperature.forecast60", round(r.T60, 2), ts, src, k=k)
        # pico sin freno dentro de los 30 s con el límite actual, el control actúa también por él (26/11, abB3)
        b.tag("GD.PC1.temperature.max30", round(max(r.T30, r.Tmax30), 2), ts, src, k=k)
        b.tag("GD.PC1.temperature.forecast30.subir", round(max(r_sub.T30, r_sub.Tmax30), 2), ts, src, k=k)
        if picos is not None:
            b.tag("GD.PC1.temperature.max30.limites", picos, ts, src, k=k)
        b.tag("GD.PC1.temperature.forecast30.ventilador", round(r_fan.T30, 2), ts, "sim", k=k)
        b.tag("GD.PC1.temperature.timetotarget", None if math.isinf(r.t_objetivo) else r.t_objetivo, ts, src, k=k)
        b.tag("GD.PC1.temperature.throttling", int(r.throttling_previsto), ts, src, k=k)
        b.tag("GD.PC1.temperature.sin_gemelo", None if Tg is None else round(Tg, 2), ts, src, k=k)
        lento = (self.estado, None if mae is None else round(mae, 1), round(r.Ta_ef, 1), r.estado_politica)
        if lento != getattr(self, "lento_ant", None) or self.ciclo % 10 == 0:    # menos mensajes, menos CPU (REQ-0110)
            self.lento_ant = lento
            b.tag("GD.PC1.model.estado", self.estado, ts, src)
            b.tag("GD.PC1.model.mae30", None if mae is None else round(mae, 2), ts, src)
            b.tag("GD.PC1.model.ta", round(r.Ta_ef, 2), ts, src)
            b.tag("GD.PC1.model.turbo", r.estado_politica, ts, src)
        b.latido(self.ciclo, self.estado, version=self.p.version, ms=round(ms, 1))
        if self.ciclo % 300 == 0:
            logging.info("ciclo %d, T %.1f, T30 %.1f, T60 %.1f, estado %s, mae %s, %.1f ms", self.ciclo, T, r.T30, r.T60,
                         self.estado, None if mae is None else round(mae, 2), ms)
        self.ciclo += 1

    def vigilar_error(self, ahora, T, T30):
        """Compara con la medida las predicciones hechas hace 30 s, sin los instantes con cambio de carga."""
        carga = self.ult.get("carga", (0.0,))[0]
        self.carga5.append(carga)
        cm = sum(self.carga5) / len(self.carga5)
        for e in self.pendientes:
            e[3] = max(e[3], abs(cm - e[2]))
        while self.pendientes and ahora - self.pendientes[0][0] >= 30 - 0.5:
            t0, pred, _, desv = self.pendientes.popleft()
            if ahora - t0 <= 31.5 and desv < 15:
                self.errores.append((ahora, abs(pred - T)))
        self.pendientes.append([ahora, T30, cm, 0.0])
        while self.errores and ahora - self.errores[0][0] > 600:
            self.errores.popleft()

    def mae(self):
        if len(self.errores) < 120:
            return None
        return sum(e for _, e in self.errores) / len(self.errores)

    def ejecutar(self):
        self.bus.arrancar()
        logging.info("modelo %s cargado (%s nodos), objetivo %.0f °C", self.p.version, self.p.nodos, T_OBJ)
        while not self.bus.parada.wait(5):
            T = self.ult.get("T")
            if T is None or time.monotonic() - T[3] > 5:
                if self.estado != "sin_datos":
                    logging.warning("sin datos de temperatura")
                self.estado = "sin_datos"
                self.bus.tag("GD.PC1.model.estado", "sin_datos")
                self.bus.latido(self.ciclo, "sin_datos", version=self.p.version)
        self.bus.cerrar()


if __name__ == "__main__":
    gdbus.configurar_log("modelo")
    ServicioModelo().ejecutar()
