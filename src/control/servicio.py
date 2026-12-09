"""Servicio de control (UD-08, gd-control). Cierra el bucle sobre el límite del procesador.

Regla (SRS v0.5)
- REQ-0030. Si la temperatura prevista a 30 s supera la objetivo menos el margen (90 - 2 = 88 °C), baja el límite un
  escalón del 10 %. La primera bajada sale en cuanto llega la predicción, las siguientes con al menos 20 s entre cambios.
- REQ-0031. Lo sube un escalón cuando la prevista a 30 s queda 7 °C o más por debajo de la objetivo (83 °C) y además
  el modelo prevé que con el escalón subido el pico de los 30 s siguientes también quedaría por debajo de 83 °C. Con
  88 °C el control oscilaba, al subir volvía el turbo y el chip llegaba a 94 °C en 10 s (prueba bc3, 24/11).
- REQ-0033. Nunca por debajo del mínimo de seguridad (60 %) ni por encima del 100 %.
- REQ-0034. Aviso si el límite está en el mínimo y la prevista sigue por encima de la objetivo.
- REQ-0083. No actúa si la última temperatura tiene más de 3 s. Con más de 30 s sin datos, o con el modelo en alarma,
  vuelve al 100 % (vuelta a fábrica).
- REQ-0035. Modo recomendación, publica el límite que aplicaría sin aplicarlo. Modo apagado, deja el 100 %.
- REQ-0102. Cada cambio se registra con su valor, su motivo y su marca temporal en el bus y en SQLite.
Al parar (orden de parada o SIGTERM de Docker) deja el 100 %. El vigilante (UD-02) cubre el caso de que muera sin parar.
Con datos simulados (src = "sim", gd-simulador) las órdenes van a gd/pc1/sim/cmd/... y nunca al conector real, y el
control puede usar el ventilador virtual (el actuador del borrador). El modelo publica la temperatura prevista a 30 s si
el ventilador fuera al máximo (forecast30.ventilador). Si con el ventilador basta para quedar por debajo del umbral, sube las RPM un
15 % sobre las actuales en cada paso, como mucho cada 10 s y hasta 5400 RPM, sin tocar el límite. Si no basta, como
ocurre durante el turbo, va directamente al límite. Al restituir sube primero el límite y después devuelve el
ventilador, un paso cada 20 s, a la curva de fábrica.
Configuración en gd/pc1/config (retenido), clave "control".
Uso. python src/control/servicio.py (en el contenedor gd-control)
"""
import json
import logging
import queue
import signal
import sqlite3
import sys
import threading
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comun"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modelo"))
import gdbus  # noqa: E402
from rc import ESCALONES_LIMITE, escalon_abajo, escalon_arriba  # noqa: E402   tabla de escalones 100, 99, 90, 80, 70, 60 (26/11)

RAIZ = gdbus.RAIZ
DB = RAIZ / "data" / "control" / "eventos.sqlite"
DEFECTO = dict(modo="automatico", estrategia="reglas", T_obj=90.0, margen=2.0, histeresis=5.0, escalon=10, minimo=60, intervalo=20.0)
ESTRATEGIAS = ("reglas", "predictivo")
RPM_MIN, RPM_MAX, PASO_FAN, INTERVALO_FAN = 1900.0, 5400.0, 0.15, 10.0
LIMITES_CONFIG = dict(T_obj=(70, 95), margen=(0, 10), histeresis=(1, 15), escalon=(5, 20), minimo=(60, 100), intervalo=(5, 120))


class EscritorDB:
    """Escribe en SQLite desde un hilo propio, para que el bucle de control y el hilo del bus no esperen nunca al disco.
    La base está en una carpeta de Windows montada en el contenedor. Con la CPU al 100 % cada commit tardaba de 1,2 a
    2,8 s, el latido del control se cortaba hasta 3,9 s y el vigilante restituía el 100 % con el control vivo (demo del
    09/12). Las sentencias se aplican en el mismo orden en que se piden."""

    def __init__(self, db):
        self.db = db
        self.cola = queue.Queue()
        threading.Thread(target=self.bucle, name="escritor-db", daemon=True).start()

    def __call__(self, sql, params=()):
        self.cola.put((sql, params))

    def bucle(self):
        while True:
            lote = [self.cola.get()]
            while not self.cola.empty():               # junta lo pendiente en un solo commit
                lote.append(self.cola.get_nowait())
            try:
                for sql, params in lote:
                    self.db.execute(sql, params)
                self.db.commit()
            except Exception:
                logging.exception("error al escribir en %s", DB)
            finally:
                for _ in lote:
                    self.cola.task_done()

    def vaciar(self, espera=5.0):
        """Espera a que se escriba lo pendiente (al parar el servicio y en las pruebas)."""
        fin = time.monotonic() + espera
        while self.cola.unfinished_tasks and time.monotonic() < fin:
            time.sleep(0.02)


class Control:
    def __init__(self):
        self.cfg = dict(DEFECTO)
        self.v = {}                       # tag, (valor, recibido en monotonic)
        self.limite = None                # límite aplicado según la realimentación del conector
        self.objetivo_lim = None          # último límite ordenado
        self.t_cambio = -1e9
        self.t_aviso_min = -1e9
        self.ciclo = 0
        self.estado = "iniciando"
        self.src = "real"
        self.fan_cmd = None                # orden del ventilador virtual en %, None es la curva de fábrica
        self.t_fan = -1e9
        DB.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(DB, check_same_thread=False)
        self.db.execute("""create table if not exists cambios (ts text, anterior integer, nuevo integer, motivo text,
                           T real, T30 real, modo text, id text, ok integer, ms integer, respuesta text)""")
        self.db.execute("create table if not exists ventilador (ts text, anterior real, nuevo real, motivo text, T real, T30 real, src text)")
        if "contexto" not in {c[1] for c in self.db.execute("pragma table_info(cambios)")}:
            # contexto de cada decisión (regla, umbrales, pico previsto), para explicarla en el cuadro de mando (25/11)
            self.db.execute("alter table cambios add column contexto text")
        self.db.commit()
        self.registrar = EscritorDB(self.db)     # a partir de aquí solo escribe el hilo del escritor
        self.bus = gdbus.Servicio("control", "CONTROL", {
            "gd/pc1/gd/+": self.al_gd,
            "gd/pc1/tag/PC1.CPU.temperature": self.al_tag,
            "gd/pc1/tag/PC1.FAN1.rpm": self.al_tag,
            "gd/pc1/tag/PC1.CPU.powerlimit.command.feedback": self.al_tag,
            "gd/pc1/cmd/powerlimit/resultado": self.al_resultado,
            "gd/pc1/sim/cmd/powerlimit/resultado": self.al_resultado,
            "gd/pc1/config": self.al_config,
        })

    # ---------------------------------------------------------------- entradas
    def al_gd(self, tema, d):
        self.v[d.get("t")] = (d.get("v"), time.monotonic(), d.get("k", 0))

    def al_tag(self, tema, d):
        self.v[d.get("t")] = (d.get("v"), time.monotonic(), d.get("k", 0))
        if d.get("t") == "PC1.CPU.temperature":
            self.src = d.get("src", "real")
        if d.get("t") == "PC1.CPU.powerlimit.command.feedback" and d.get("v") is not None:
            L = int(round(float(d["v"])))
            # una lectura que contradice la orden de hace menos de 6 s está caducada (la tomó el hilo lento del conector
            # justo antes de aplicar la orden y llegó después, A/B abB2 del 26/11), la buena llega con el resultado
            if self.objetivo_lim is not None and L != self.objetivo_lim and time.monotonic() - self.t_cambio < 6.0:
                return
            self.limite = L

    def al_resultado(self, tema, d):
        self.registrar("update cambios set ok = ?, ms = ?, respuesta = ? where id = ?",
                       (int(bool(d.get("ok"))), d.get("ms"), d.get("motivo", ""), d.get("id")))
        if d.get("aplicado") is not None:
            self.limite = int(d["aplicado"])
        if not d.get("ok"):
            logging.warning("el conector rechazó la orden %s", d)
            self.bus.alerta("aviso", "CTL-ORDEN", f"El conector no aplicó el límite pedido, {d.get('motivo')}")

    def al_config(self, tema, d):
        nuevo = dict(self.cfg)
        for k, val in (d.get("control") or {}).items():
            if k == "modo" and val in ("automatico", "recomendacion", "apagado"):
                nuevo[k] = val
            elif k == "estrategia" and val in ESTRATEGIAS:
                nuevo[k] = val
            elif k in LIMITES_CONFIG and isinstance(val, (int, float)) and LIMITES_CONFIG[k][0] <= val <= LIMITES_CONFIG[k][1]:
                nuevo[k] = val
            else:
                logging.warning("configuración rechazada %s = %s", k, val)
        if nuevo != self.cfg:
            logging.info("configuración %s", nuevo)
            self.cfg = nuevo

    def valor(self, tag, edad_max):
        x = self.v.get(tag)
        if x is None or time.monotonic() - x[1] > edad_max or x[0] is None:
            return None
        return x[0]

    # ---------------------------------------------------------------- acciones
    def contexto(self, regla, **extra):
        """Datos con los que se tomó una decisión, para explicarla después (cuadro de mando, tarjeta de por qué)."""
        c = self.cfg
        r = lambda x: None if x is None else round(float(x), 2)
        return {"regla": regla, "T_obj": c["T_obj"], "umbral_bajar": c["T_obj"] - c["margen"],
                "umbral_subir": c["T_obj"] - c["margen"] - c["histeresis"], "escalon": c["escalon"], "intervalo": c["intervalo"],
                "minimo": c["minimo"], "T60": r(self.valor("GD.PC1.temperature.forecast60", 3.0)),
                "T30_subir": r(self.valor("GD.PC1.temperature.forecast30.subir", 3.0)),
                "s_desde_anterior": round(time.monotonic() - self.t_cambio, 1) if self.t_cambio > 0 else None,
                # los booleanos (primera) se guardan como true o false, bool es un int en Python (pruebas automáticas, 01/12)
                **{k: r(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v for k, v in extra.items()}}

    def ordenar(self, nuevo, motivo, T, T30, contexto=None):
        anterior = self.limite
        id_ = uuid.uuid4().hex[:12]
        ts = gdbus.ahora_iso()
        tema = "gd/pc1/sim/cmd/powerlimit" if self.src == "sim" else "gd/pc1/cmd/powerlimit"
        self.bus.publicar(tema, {"v": int(nuevo), "id": id_, "ts": ts, "motivo": motivo, "T30": T30})
        self.registrar("insert into cambios (ts, anterior, nuevo, motivo, T, T30, modo, id, ok, ms, respuesta, contexto) "
                       "values (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (ts, anterior, int(nuevo), motivo, T, T30, self.cfg["modo"], id_, None, None, None,
                        json.dumps(contexto, ensure_ascii=False) if contexto else None))
        self.bus.publicar("gd/pc1/evento/control", {"ts": ts, "anterior": anterior, "nuevo": int(nuevo), "motivo": motivo,
                                                    "T": T, "T30": T30, "modo": self.cfg["modo"], "id": id_,
                                                    "actuador": "limite", "src": self.src, "contexto": contexto})
        logging.info("límite %s a %s, %s (T %s, T30 %s)", anterior, nuevo, motivo, T, T30)
        self.objetivo_lim = int(nuevo)
        self.t_cambio = time.monotonic()

    def ordenar_ventilador(self, nuevo, motivo, T, T30):
        """Solo con datos simulados. Orden al ventilador virtual en % (None vuelve a la curva de fábrica)."""
        if self.src != "sim":
            return
        ts = gdbus.ahora_iso()
        self.bus.publicar("gd/pc1/sim/cmd/fan", {"v": nuevo, "id": uuid.uuid4().hex[:12], "ts": ts, "motivo": motivo})
        self.registrar("insert into ventilador values (?,?,?,?,?,?,?)", (ts, self.fan_cmd, nuevo, motivo, T, T30, self.src))
        self.bus.publicar("gd/pc1/evento/control", {"ts": ts, "anterior": self.fan_cmd, "nuevo": nuevo, "motivo": motivo, "T": T, "T30": T30,
                                                    "modo": self.cfg["modo"], "actuador": "ventilador", "src": self.src})
        logging.info("ventilador virtual %s a %s, %s", self.fan_cmd, nuevo, motivo)
        self.fan_cmd, self.t_fan = nuevo, time.monotonic()

    def decidir_ventilador(self, T, T30, L, umbral_bajar, umbral_subir):
        """Ventilador virtual primero (solo simulación). Devuelve True si ha actuado o espera, y el límite no se toca."""
        rpm = self.valor("PC1.FAN1.rpm", 10.0) or RPM_MIN
        desde = time.monotonic() - self.t_fan
        T30v = self.valor("GD.PC1.temperature.forecast30.ventilador", 3.0)
        basta = T30v is not None and T30v < umbral_bajar
        if T30 >= umbral_bajar and basta and (self.fan_cmd is None or self.fan_cmd < 100):
            if desde >= INTERVALO_FAN:
                # cada paso parte de lo que gira ahora o de la orden anterior, lo que sea mayor, para que siempre sume
                rpm_orden = RPM_MIN + (self.fan_cmd or 0.0) / 100 * (RPM_MAX - RPM_MIN)
                objetivo = min(RPM_MAX, max(rpm, rpm_orden) * (1 + PASO_FAN))
                cmd = round((objetivo - RPM_MIN) / (RPM_MAX - RPM_MIN) * 100, 1)
                self.ordenar_ventilador(min(100.0, cmd), f"T30 {T30:.1f} °C supera {umbral_bajar:.0f} °C, ventilador a {objetivo:.0f} RPM", T, T30)
            return True
        if T30 <= umbral_subir and L >= 100 and self.fan_cmd is not None and desde >= self.cfg["intervalo"]:
            cmd = self.fan_cmd - 20
            self.ordenar_ventilador(None if cmd <= 0 else cmd, f"T30 {T30:.1f} °C por debajo de {umbral_subir:.0f} °C, ventilador hacia la curva de fábrica", T, T30)
        return False

    def propuesta_predictiva(self, picos, L, T, T30, pico, puede_bajar, desde, umbral_bajar, umbral_subir):
        """Elige con el modelo. Baja (aunque sea varios escalones) al límite más alto cuyo pico previsto a 30 s queda por
        debajo del umbral de actuación, y sube solo cuando ha pasado el intervalo y el pico con el límite nuevo queda por
        debajo del umbral de vuelta (la misma histéresis que las reglas, REQ-0031). Nunca baja del mínimo."""
        c = self.cfg

        def p(e):
            v = picos.get(str(int(e)))
            return float(v) if isinstance(v, (int, float)) else None
        tabla = [e for e in ESCALONES_LIMITE if e >= c["minimo"]]
        seguros = [e for e in tabla if p(e) is not None and p(e) < umbral_bajar]
        objetivo = max(seguros) if seguros else float(c["minimo"])
        resumen = {str(int(e)): p(e) for e in ESCALONES_LIMITE if p(e) is not None}
        if objetivo < L and puede_bajar:
            nuevo = int(objetivo)
            motivo = (f"pico previsto {p(L):.1f} °C con el {L} %, el {nuevo} % es el límite más alto que lo deja bajo {umbral_bajar:.0f} °C"
                      if p(L) is not None else f"el {nuevo} % es el límite más alto con el pico previsto bajo {umbral_bajar:.0f} °C")
            return (nuevo, motivo, self.contexto("predictivo", T=T, T30=T30, pico30=pico, L=L, picos=resumen, objetivo=nuevo,
                                                 primera=L == 100, escalon=L - nuevo, sentido="bajar"))
        if objetivo > L and desde >= c["intervalo"]:
            subibles = [e for e in tabla if e > L and p(e) is not None and p(e) <= umbral_subir]
            if subibles:
                nuevo = int(max(subibles))
                return (nuevo, f"con el {nuevo} % el pico previsto es de {p(nuevo):.1f} °C, por debajo de {umbral_subir:.0f} °C",
                        self.contexto("predictivo", T=T, T30=T30, pico30=pico, L=L, picos=resumen, objetivo=nuevo,
                                      escalon=nuevo - L, sentido="subir"))
        return None

    def decidir(self):
        c = self.cfg
        T = self.valor("PC1.CPU.temperature", 3.0)
        T30 = self.valor("GD.PC1.temperature.forecast30", 3.0)
        T30s = self.valor("GD.PC1.temperature.forecast30.subir", 3.0)
        pico = self.valor("GD.PC1.temperature.max30", 3.0)
        # se actúa por la temperatura a 30 s o por el pico dentro de esos 30 s, lo que sea mayor. Con turbo a carga
        # parcial la T30 se quedaba en 77 °C (el modelo espera que el turbo acabe antes) mientras el pico pasaba de 88
        # y el chip llegaba al freno con el límite al 100 % (A/B abB3, 26/11). Con el pico se anticipan 8 de 8 episodios
        # de abA2 frente a 6 de 8, sin falsas alarmas (src/modelo/validar_pico.py).
        riesgo = T30 if pico is None or T30 is None else max(T30, pico)
        est_modelo = self.valor("GD.PC1.model.estado", 10.0)
        L = self.limite
        if L is None:
            return "sin_realimentacion", None
        umbral_bajar = c["T_obj"] - c["margen"]
        umbral_subir = c["T_obj"] - c["margen"] - c["histeresis"]
        desde = time.monotonic() - self.t_cambio
        # vuelta a fábrica
        if c["modo"] == "apagado":
            if L < 100 and desde > 3:
                self.ordenar(100, "modo apagado, vuelta a fábrica", T, T30, self.contexto("apagado"))
            if self.fan_cmd is not None:
                self.ordenar_ventilador(None, "modo apagado, ventilador a la curva de fábrica", T, T30)
            return "apagado", None
        sin_datos = self.valor("PC1.CPU.temperature", 30.0) is None
        if sin_datos or est_modelo == "alarma":
            if L < 100 and desde > 3 and c["modo"] == "automatico":
                self.ordenar(100, "modelo en alarma" if not sin_datos else "más de 30 s sin datos", T, T30,
                             self.contexto("sin_datos" if sin_datos else "modelo_alarma"))
            return ("modelo_en_alarma" if not sin_datos else "sin_datos"), None
        if T is None or T30 is None:
            return "datos_obsoletos", None            # REQ-0083
        if self.src == "sim" and c["modo"] == "automatico" and self.decidir_ventilador(T, T30, L, umbral_bajar, umbral_subir):
            return "ventilador", None
        propuesta = None
        # la primera bajada de un episodio (desde el 100 %) no espera el intervalo, solo la confirmación de la anterior
        puede_bajar = desde >= c["intervalo"] or (L == 100 and desde >= 3)
        # escalones de la tabla rc.ESCALONES_LIMITE (100, 99, 90, 80, 70, 60), la primera bajada al 99 % ya quita el turbo
        picos = self.valor("GD.PC1.temperature.max30.limites", 3.0) if c["estrategia"] == "predictivo" else None
        if isinstance(picos, dict) and picos:
            # estrategia predictiva (02/12), el límite más alto cuyo pico previsto queda bajo el umbral. Sin las
            # predicciones de cada límite (modelo caído o versión antigua) se sigue con las reglas de siempre
            propuesta = self.propuesta_predictiva(picos, L, T, T30, pico, puede_bajar, desde, umbral_bajar, umbral_subir)
        elif riesgo >= umbral_bajar and L > c["minimo"] and puede_bajar:
            nuevo = int(escalon_abajo(L, c["minimo"]))
            motivo = f"T30 {T30:.1f} °C supera {umbral_bajar:.0f} °C" if T30 >= umbral_bajar else f"pico a 30 s {riesgo:.1f} °C supera {umbral_bajar:.0f} °C"
            propuesta = (nuevo, motivo, self.contexto("bajar", T=T, T30=T30, pico30=pico, L=L, primera=L == 100, escalon=L - nuevo))
        elif riesgo <= umbral_subir and L < 100 and desde >= c["intervalo"] and (T30s is None or T30s <= umbral_subir):
            nuevo = int(escalon_arriba(L))
            propuesta = (nuevo, f"T30 {T30:.1f} °C por debajo de {umbral_subir:.0f} °C",
                         self.contexto("subir", T=T, T30=T30, pico30=pico, L=L, escalon=nuevo - L))
        if L <= c["minimo"] and riesgo > c["T_obj"] and time.monotonic() - self.t_aviso_min > 60:   # REQ-0034
            self.bus.alerta("alarma", "CTL-MINIMO", f"Límite en el mínimo ({L} %) y temperatura prevista {T30:.1f} °C, "
                                                     "el gemelo no puede evitar el freno térmico", T30=T30)
            self.t_aviso_min = time.monotonic()
        if propuesta and c["modo"] == "automatico":
            self.ordenar(propuesta[0], propuesta[1], T, T30, propuesta[2])
            return "actuando", propuesta[0]
        if propuesta:
            return "recomendando", propuesta[0]
        return ("limitando" if L < 100 else "vigilando"), None

    def ejecutar(self):
        signal.signal(signal.SIGTERM, lambda *a: self.bus.parada.set())
        self.bus.arrancar()
        logging.info("control en marcha, %s", self.cfg)
        proximo = time.monotonic()
        while not self.bus.parada.is_set():
            try:
                self.estado, recomendado = self.decidir()
            except Exception:
                logging.exception("error en la decisión")
                self.estado, recomendado = "error", None
            b = self.bus
            rec = recomendado if self.cfg["modo"] == "recomendacion" else None
            actual = (self.estado, self.cfg["modo"], self.limite, rec, self.fan_cmd, self.src)
            if actual != getattr(self, "tags_ant", None) or self.ciclo % 10 == 0:     # menos mensajes (REQ-0110)
                self.tags_ant = actual
                b.tag("GD.PC1.control.estado", self.estado)
                b.tag("GD.PC1.control.modo", self.cfg["modo"])
                b.tag("GD.PC1.control.limite", self.limite)
                b.tag("GD.PC1.control.recomendacion", rec)
                b.tag("GD.PC1.control.ventilador", self.fan_cmd, src=self.src)
            b.latido(self.ciclo, self.estado, limite=self.limite, modo=self.cfg["modo"])
            if self.ciclo % 300 == 0:
                logging.info("ciclo %d, estado %s, límite %s", self.ciclo, self.estado, self.limite)
            self.ciclo += 1
            proximo += 1.0
            self.bus.parada.wait(max(0.0, proximo - time.monotonic()))
        if self.limite is not None and self.limite < 100:          # parada ordenada, vuelta a fábrica
            self.ordenar(100, "parada del servicio de control", self.valor("PC1.CPU.temperature", 5), None)
            time.sleep(1.5)
        self.registrar.vaciar()
        self.bus.cerrar()


if __name__ == "__main__":
    gdbus.configurar_log("control")
    Control().ejecutar()
