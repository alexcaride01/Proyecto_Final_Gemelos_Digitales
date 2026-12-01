"""Servicio de diagnóstico (UD-07, gd-diagnostico). Vigila al propio gemelo y la salud térmica del activo.

- Estado de los servicios (REQ-0084). A partir de los latidos publica cada 2 s en gd/pc1/sistema/estado (retenido) el
  estado de cada servicio, activo, caído o sin latido, con la antigüedad del último latido. Cada cambio de estado se
  avisa en gd/pc1/alerta (DIA-SERVICIO) y queda en el registro central de incidencias data/logs/incidencias.jsonl,
  junto con todas las alertas del sistema.
- Resistencia térmica (REQ-0060). En cada carga sostenida (carga del 80 % o más, potencia estable y temperatura
  estable durante 120 s) calcula la resistencia térmica efectiva del conjunto, (T - Ta) / P, y la compara con la del
  modelo MOD-001 a las mismas RPM. Si se aleja más de un 15 % avisa (DIA-RESISTENCIA), porque indica polvo, pasta
  térmica degradada o un cambio en la refrigeración.
- Vigencia del modelo (REQ-0085). Publica la versión y la fecha de calibración de MOD-001 y avisa (DIA-MODELO) si han
  pasado más de 30 días o si cambia la configuración as-built de la maqueta digital (docs/maqueta/maqueta_PC1.json).
Uso. python src/diagnostico/servicio.py (en el contenedor gd-diagnostico)
"""
import collections
import hashlib
import json
import logging
import sys
import time
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "comun"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modelo"))
import gdbus  # noqa: E402
import rc  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tendencia  # noqa: E402

RAIZ = gdbus.RAIZ
INCIDENCIAS = RAIZ / "data" / "logs" / "incidencias.jsonl"
REFERENCIA = RAIZ / "data" / "diagnostico" / "referencia.json"
MAQUETA = RAIZ / "docs" / "maqueta" / "maqueta_PC1.json"
SERVICIOS = ("conector", "vigilante", "registrador", "modelo", "control", "alertas", "escenarios", "diagnostico")
OPCIONALES = ("simulador", "ihm")              # solo se vigilan si alguna vez han emitido latido
SIN_LATIDO_S = 5.0
VENTANA_S, DESVIO_MAX = 120, 0.15
DIAS_MAX = 30


class Diagnostico:
    def __init__(self):
        self.latidos = {}                         # servicio, (monotonic, estado, ts)
        self.estado_ant = {}
        self.muestras = collections.deque(maxlen=VENTANA_S)   # (T, P, rpm, carga)
        self.ult = {}
        self.t_resistencia = 0.0
        self.aviso_modelo = None
        self.p = rc.Parametros.cargar()
        self.bus = gdbus.Servicio("diagnostico", "DIAGNOSTICO", {
            "gd/pc1/latido/+": self.al_latido,
            "gd/pc1/alerta": self.al_alerta,
            "gd/pc1/tag/+": self.al_tag,
        })

    def incidencia(self, **d):
        INCIDENCIAS.parent.mkdir(parents=True, exist_ok=True)
        with open(INCIDENCIAS, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": gdbus.ahora_iso(), **d}, ensure_ascii=False) + "\n")

    # ------------------------------------------------------------ entradas
    def al_latido(self, tema, d):
        self.latidos[tema.rsplit("/", 1)[1]] = (time.monotonic(), d.get("estado"), d.get("ts"))

    def al_alerta(self, tema, d):
        self.incidencia(tipo="alerta", **{k: d.get(k) for k in ("origen", "nivel", "codigo", "texto")})

    def al_tag(self, tema, d):
        t = d.get("t")
        if t in ("PC1.CPU.temperature", "PC1.CPU.power", "PC1.FAN1.rpm", "PC1.CPU.load"):
            self.ult[t] = d.get("v")
            if t == "PC1.CPU.temperature" and None not in [self.ult.get(x) for x in ("PC1.CPU.power", "PC1.FAN1.rpm", "PC1.CPU.load")]:
                self.muestras.append((d["v"], self.ult["PC1.CPU.power"], self.ult["PC1.FAN1.rpm"], self.ult["PC1.CPU.load"]))
                self.src = d.get("src", "real")

    # ------------------------------------------------------------ servicios
    def estados(self):
        ahora = time.monotonic()
        res = {}
        for s in SERVICIOS + tuple(x for x in OPCIONALES if x in self.latidos):
            if s == "diagnostico":
                res[s] = dict(estado="activo", hace_s=0.0)
                continue
            t, est, ts = self.latidos.get(s, (None, None, None))
            if t is None:
                res[s] = dict(estado="sin_latido", hace_s=None)
            elif est in ("caido", "parado"):
                res[s] = dict(estado=est, hace_s=round(ahora - t, 1))
            elif ahora - t > SIN_LATIDO_S:
                res[s] = dict(estado="sin_latido", hace_s=round(ahora - t, 1))
            else:
                res[s] = dict(estado="activo", hace_s=round(ahora - t, 1), detalle=est)
        for s, r in res.items():
            ant = self.estado_ant.get(s)
            if ant is not None and ant != r["estado"]:
                nivel = "info" if r["estado"] == "activo" else "aviso"
                texto = f"El servicio {s} pasa de {ant} a {r['estado']}"
                self.bus.alerta(nivel, "DIA-SERVICIO", texto, servicio=s)
                self.incidencia(tipo="servicio", servicio=s, de=ant, a=r["estado"])
                logging.warning(texto)
            self.estado_ant[s] = r["estado"]
        return res

    # ------------------------------------------------------------ resistencia térmica
    def resistencia(self):
        if len(self.muestras) < VENTANA_S or time.monotonic() - self.t_resistencia < VENTANA_S:
            return None
        T = [m[0] for m in self.muestras]
        P = [m[1] for m in self.muestras]
        rpm = [m[2] for m in self.muestras]
        carga = [m[3] for m in self.muestras]
        Pm = sum(P) / len(P)
        if not tendencia.estable(T, P, carga):
            return None
        self.t_resistencia = time.monotonic()
        Tm, rm = sum(T) / len(T), sum(rpm) / len(rpm)
        R_med = (Tm - self.p.Ta) / Pm
        R_ref = self.p.r_total(rm)
        desvio = R_med / R_ref - 1
        r = dict(R_medida=round(R_med, 4), R_modelo=round(R_ref, 4), desvio=round(desvio, 4), T=round(Tm, 1), P=round(Pm, 1),
                 rpm=round(rm), src=getattr(self, "src", "real"))
        self.bus.tag("GD.PC1.diag.resistencia", r["R_medida"], src=r["src"])
        self.bus.tag("GD.PC1.diag.resistencia.desvio", r["desvio"], src=r["src"])
        self.incidencia(tipo="resistencia", **r)
        if abs(desvio) > DESVIO_MAX:
            self.bus.alerta("aviso", "DIA-RESISTENCIA", f"La resistencia térmica medida se aleja un {desvio * 100:+.0f} % de la del modelo, "
                                                         "revisar la refrigeración y recalibrar", **r)
        logging.info("resistencia térmica %s", r)
        if r["src"] == "real":                       # las del simulador no cuentan para el mantenimiento
            tendencia.guardar({"ts": gdbus.ahora_iso(), **r, "modelo": self.p.version, "origen": "en_vivo"})
            self.mantenimiento()
        return r

    # ------------------------------------------------------------ mantenimiento predictivo (26/11)
    def mantenimiento(self):
        """Tendencia del desvío de la resistencia térmica y fecha prevista para limpiar o cambiar la pasta."""
        t = tendencia.tendencia()
        self.bus.tag("GD.PC1.diag.mantenimiento", t)
        if t.get("estado") in ("vigilar", "mantenimiento") and t.get("estado") != getattr(self, "aviso_mant", None):
            texto = ("La refrigeración ya está un {:+.0f} % peor que la del modelo, conviene limpiar el disipador o cambiar la pasta".format(t["desvio_tendencia"] * 100)
                     if t["estado"] == "mantenimiento" else
                     "Al ritmo actual la refrigeración llegará al 15 % de desvío hacia el {} ({} días), conviene planificar la limpieza".format(t["fecha_prevista"], round(t["dias_hasta_umbral"])))
            self.bus.alerta("aviso", "DIA-MANTENIMIENTO", texto, **{k: t.get(k) for k in ("fecha_prevista", "pendiente_pct_semana", "n")})
        self.aviso_mant = t.get("estado")
        return t

    # ------------------------------------------------------------ vigencia del modelo
    def vigencia(self):
        self.p = rc.Parametros.cargar()
        dias = (date.today() - date.fromisoformat(self.p.fecha)).days if self.p.fecha else None
        huella = hashlib.sha256(MAQUETA.read_bytes()).hexdigest()[:16] if MAQUETA.exists() else None
        ref = json.loads(REFERENCIA.read_text(encoding="utf-8")) if REFERENCIA.exists() else {}
        if ref.get("version") != self.p.version or "maqueta" not in ref:      # referencia nueva tras cada calibración
            ref = dict(version=self.p.version, maqueta=huella, fecha=datetime.now().isoformat(timespec="seconds"))
            REFERENCIA.parent.mkdir(parents=True, exist_ok=True)
            REFERENCIA.write_text(json.dumps(ref, ensure_ascii=False, indent=1), encoding="utf-8")
        motivos = []
        if dias is not None and dias > DIAS_MAX:
            motivos.append(f"la última calibración tiene {dias} días")
        if huella != ref["maqueta"]:
            motivos.append("la configuración registrada en la maqueta digital ha cambiado")
        self.bus.tag("GD.PC1.model.version", self.p.version)
        self.bus.tag("GD.PC1.model.fecha_calibracion", self.p.fecha)
        self.bus.tag("GD.PC1.model.dias_calibracion", dias)
        clave = "; ".join(motivos) or None
        if clave and clave != self.aviso_modelo:
            self.bus.alerta("aviso", "DIA-MODELO", f"Hay que revalidar el modelo {self.p.version}, {clave}", dias=dias)
        self.aviso_modelo = clave

    def ejecutar(self):
        self.bus.arrancar()
        logging.info("diagnóstico en marcha, modelo %s", self.p.version)
        time.sleep(SIN_LATIDO_S + 1)               # deja llegar los latidos antes de juzgar
        ciclo = 0
        while not self.bus.parada.wait(2.0):
            try:
                est = self.estados()
                self.bus.publicar("gd/pc1/sistema/estado", {"ts": gdbus.ahora_iso(), "servicios": est}, retenido=True)
                self.resistencia()
                if ciclo % 1800 == 0:               # cada hora
                    self.vigencia()
                    self.mantenimiento()
            except Exception:
                logging.exception("error en el diagnóstico")
            self.bus.latido(ciclo, "activo")
            ciclo += 1
        self.bus.cerrar()


if __name__ == "__main__":
    gdbus.configurar_log("diagnostico")
    Diagnostico().ejecutar()
