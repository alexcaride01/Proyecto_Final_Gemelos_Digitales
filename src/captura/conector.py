"""Conector edge del gemelo digital (UD-01).

Lee cada segundo la telemetría térmica del portátil PC1, asigna a cada valor su calidad de comunicación (Q) y su
código de coherencia (K) y la publica en el bus MQTT con el formato de tag de la guía (t, v, q, k, ts, src, seq).
Si el bus no está disponible guarda los mensajes en un búfer local y los reenvía al reconectar.

Desde la Fase 3 es además el único escritor ordinario sobre el activo. Acepta por gd/pc1/cmd/powerlimit el límite del
procesador (PROCTHROTTLEMAX) con una lista blanca de enteros entre 60 y 100 % y órdenes de menos de 10 s, lo aplica
con la API de energía de Windows (src/comun/potencia.py) en un hilo propio, lo vuelve a leer y publica el resultado.
Al parar de forma ordenada deja el 100 %. Corre con prioridad alta para no perder ciclos cuando la carga satura la CPU.
Requisitos cubiertos. REQ-0010, REQ-0011, REQ-0012, REQ-0014, REQ-0033, REQ-0082, REQ-0090, REQ-0122.

Uso (como administrador). .venv\\Scripts\\python.exe src\\captura\\conector.py [--duracion S] [--sin-bus] [--ver]
"""
import argparse
import ctypes
import json
import logging
import math
import queue
import sys
import threading
import time
import uuid
from ctypes import wintypes
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import potencia  # noqa: E402

LHM_DIR = RAIZ / "tools" / "LibreHardwareMonitor-0.9.6"
BUFER = RAIZ / "data" / "buffer" / "conector.jsonl"
LOG = RAIZ / "data" / "logs" / "conector.log"
ENV = RAIZ / "config" / ".env"

# Catalogo de señales del CONOPS v0.4 (tabla 9) con su rango fisico para el codigo de coherencia K
# (nombre, unidad, minimo, maximo, periodo en s)
CATALOGO = {
    "PC1.CPU.temperature": ("°C", 0, 105, 1),
    "PC1.CPU.temperature.max": ("°C", 0, 105, 1),
    "PC1.CPU.tjmax.distance": ("°C", 0, 100, 1),
    "PC1.CPU.power": ("W", 0, 120, 1),
    "PC1.CPU.load": ("%", 0, 100, 1),
    "PC1.CPU.clock.pcore": ("MHz", 0, 5500, 1),
    "PC1.GPU.load": ("%", 0, 100, 1),
    "PC1.FAN1.rpm": ("RPM", 0, 5400, 2),
    "PC1.POWER.source": ("", 0, 1, 5),
    "PC1.POWER.mode": ("", None, None, 5),
    "PC1.SSD1.temperature": ("°C", 0, 87, 5),
    "PC1.RAM2.temperature": ("°C", 0, 85, 5),
    "PC1.BAT.voltage": ("V", 9, 13.2, 5),
    "PC1.BAT.current": ("A", -6, 6, 5),
    "PC1.BAT.power": ("W", -70, 70, 5),
    "PC1.CPU.powerlimit.command.feedback": ("%", 0, 100, 5),
    # temperatura de cada núcleo en una sola señal cada 2 s, lista [P1..P6, E1..E4] (cuadro de mando, 25/11)
    "PC1.CPU.cores.temperature": ("°C", 0, 105, 2),
}
NUCLEOS = [f"P-Core #{i}" for i in range(1, 7)] + [f"E-Core #{i}" for i in range(1, 5)]
TEMPERATURAS = {t for t, d in CATALOGO.items() if d[0] == "°C" and "distance" not in t}
K_OK, K_NO_INIC, K_CONGELADO, K_RANGO_SUP, K_RANGO_INF, K_OBSOLETO = 0, 10, 20, 30, 40, 50
MODOS = {"961cc777-2547-4f9d-8174-7d86181b8a7a": "eficiencia", "00000000-0000-0000-0000-000000000000": "equilibrado",
         "ded574b5-45a0-4f42-8737-46345c09c238": "rendimiento"}


def ahora_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def leer_env():
    d = {}
    for linea in ENV.read_text(encoding="utf-8").splitlines():
        if "=" in linea and not linea.startswith("#"):
            k, v = linea.split("=", 1)
            d[k.strip()] = v.strip()
    return d


# ------------------------------------------------------------------ Windows (ctypes)
class _SPS(ctypes.Structure):
    _fields_ = [("AC", ctypes.c_ubyte), ("Bat", ctypes.c_ubyte), ("Pct", ctypes.c_ubyte), ("Saver", ctypes.c_ubyte),
                ("Life", wintypes.DWORD), ("Full", wintypes.DWORD)]


class _GUID(ctypes.Structure):
    _fields_ = [("d1", ctypes.c_ulong), ("d2", ctypes.c_ushort), ("d3", ctypes.c_ushort), ("d4", ctypes.c_ubyte * 8)]

    def __str__(self):
        return str(uuid.UUID(bytes_le=bytes(self)))


class _PPT(ctypes.Structure):
    _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]


def es_admin():
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def excluir_ecoqos():
    """Saca el proceso de la política EcoQoS para que Windows no lo confine a los núcleos de eficiencia (REQ-0014)."""
    p = _PPT(1, 1, 0)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.SetProcessInformation.restype = wintypes.BOOL
    ok = bool(k32.SetProcessInformation(k32.GetCurrentProcess(), 4, ctypes.byref(p), ctypes.sizeof(p)))
    if not ok:
        logging.warning("SetProcessInformation falló, error %d", ctypes.get_last_error())
    return ok


def origen_alimentacion():
    s = _SPS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        raise OSError("GetSystemPowerStatus")
    return int(s.AC == 1)


def modo_energia():
    g = _GUID()
    if ctypes.windll.powrprof.PowerGetEffectiveOverlayScheme(ctypes.byref(g)) != 0:
        raise OSError("PowerGetEffectiveOverlayScheme")
    return MODOS.get(str(g), str(g))


LIMITE_MIN, LIMITE_MAX, ORDEN_CADUCA_S = 60, 100, 10


def limite_procesador():
    """Valor aplicado de PROCTHROTTLEMAX con cargador."""
    return float(potencia.leer_limite()[0])


def fijar_limite(valor):
    """Escribe PROCTHROTTLEMAX con cargador y con batería y activa el esquema. Solo valores de la lista blanca.
    Antes con powercfg.exe, que con la CPU saturada tardaba más de 5 s (prueba bc1, 24/11). Ahora por la API."""
    valor = int(valor)
    if not LIMITE_MIN <= valor <= LIMITE_MAX:
        raise ValueError(f"límite {valor} fuera de la lista blanca")
    return float(potencia.escribir_limite(valor)[0])


class Escritor(threading.Thread):
    """Aplica las órdenes de límite de una en una, fuera del bucle de 1 s (la escritura tarda unos 300 ms)."""

    def __init__(self, bus, cola_salida):
        super().__init__(name="escritor", daemon=True)
        self.bus, self.cola_salida = bus, cola_salida
        self.ordenes = queue.Queue()

    def validar(self, carga):
        try:
            d = json.loads(carga)
            v = d["v"]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or float(v) != int(v):
                return None, d, "valor no entero"
            if not LIMITE_MIN <= int(v) <= LIMITE_MAX:
                return None, d, f"fuera de la lista blanca {LIMITE_MIN} a {LIMITE_MAX}"
            edad = (datetime.now(timezone.utc) - datetime.fromisoformat(d["ts"].replace("Z", "+00:00"))).total_seconds()
            if edad > ORDEN_CADUCA_S:
                return None, d, f"orden caducada ({edad:.1f} s)"
            return int(v), d, ""
        except Exception as e:
            return None, {}, f"mensaje no válido ({e.__class__.__name__})"

    def run(self):
        while True:
            carga = self.ordenes.get()
            if carga is None:
                break
            v, d, motivo = self.validar(carga)
            t0 = time.perf_counter()
            aplicado, ok = None, False
            if v is not None:
                try:
                    aplicado = fijar_limite(v)
                    ok = aplicado == v
                    motivo = "" if ok else f"la lectura devuelve {aplicado}"
                except Exception as e:
                    motivo = f"error al escribir ({e})"
            ms = round((time.perf_counter() - t0) * 1000)
            res = {"id": d.get("id"), "pedido": d.get("v"), "aplicado": aplicado, "ok": ok, "motivo": motivo, "ms": ms, "ts": ahora_iso()}
            logging.info("orden de límite %s", res) if ok else logging.warning("orden de límite rechazada %s", res)
            self.bus.resultado(res)
            if aplicado is not None:   # confirmación inmediata en el tag de realimentación
                self.cola_salida.put((ahora_iso(), time.monotonic(), "PC1.CPU.powerlimit.command.feedback", aplicado))


# ------------------------------------------------------------------ LibreHardwareMonitor y WMI de Lenovo
class Sensores:
    def __init__(self):
        sys.path.append(str(LHM_DIR))
        import clr  # noqa (pythonnet)
        clr.AddReference("LibreHardwareMonitorLib")
        from LibreHardwareMonitor.Hardware import Computer
        self.pc = Computer()
        for p in ("IsCpuEnabled", "IsGpuEnabled", "IsMemoryEnabled", "IsStorageEnabled", "IsBatteryEnabled"):
            setattr(self.pc, p, True)
        self.pc.Open()
        hw = []

        def recorrer(h):
            h.Update()
            hw.append(h)
            for s in h.SubHardware:
                recorrer(s)
        for h in self.pc.Hardware:
            recorrer(h)
        tipo = lambda h: str(h.HardwareType)
        self.cpu = next(h for h in hw if tipo(h) == "Cpu")
        self.gpu = next((h for h in hw if tipo(h).startswith("Gpu")), None)
        self.ssd = next((h for h in hw if tipo(h) == "Storage"), None)
        self.ram = next((h for h in hw if tipo(h) == "Memory" and "Micron" in str(h.Name)), None)
        self.bat = next((h for h in hw if tipo(h) == "Battery"), None)

        def buscar(h, tipo_s, nombre, exacto=True):
            if h is None:
                return []
            return [s for s in h.Sensors if str(s.SensorType) == tipo_s and (str(s.Name) == nombre if exacto else nombre in str(s.Name))]
        self.s = {
            "T": buscar(self.cpu, "Temperature", "CPU Package"), "Tmax": buscar(self.cpu, "Temperature", "Core Max"),
            "dist": buscar(self.cpu, "Temperature", "Distance to TjMax", False), "P": buscar(self.cpu, "Power", "CPU Package"),
            "L": buscar(self.cpu, "Load", "CPU Total"), "F": [s for s in buscar(self.cpu, "Clock", "P-Core", False)],
            "G": buscar(self.gpu, "Load", "D3D 3D"), "SSD": buscar(self.ssd, "Temperature", "Composite Temperature"),
            "RAM": buscar(self.ram, "Temperature", "DIMM", False), "V": buscar(self.bat, "Voltage", "Voltage"),
            "I": buscar(self.bat, "Current", "Current", False), "BP": buscar(self.bat, "Power", "Rate", False),
        }
        # un sensor por núcleo, en el orden de NUCLEOS (None si alguno no aparece)
        self.nucleos_s = [next(iter(buscar(self.cpu, "Temperature", n)), None) for n in NUCLEOS]

    def nucleos(self):
        """Temperatura de cada núcleo ya leída en el último Update de la CPU (no hace otra lectura del hardware)."""
        vals = [None if s is None or s.Value is None else round(float(s.Value), 1) for s in self.nucleos_s]
        if all(v is None for v in vals):
            raise ValueError("sin sensores de núcleo")
        return vals

    @staticmethod
    def crear_wmi():
        """El objeto COM de WMI se crea dentro del hilo que lo usa (COM no admite compartirlo entre hilos)."""
        import win32com.client
        wmi = win32com.client.GetObject(r"winmgmts:{impersonationLevel=impersonate}!\\.\root\wmi")
        lenovo = next(iter(wmi.InstancesOf("LENOVO_OTHER_METHOD")))
        return lenovo, lenovo.Methods_("GetFeatureValue")

    @staticmethod
    def _v(lista, agregado=None):
        vals = [float(s.Value) for s in lista if s.Value is not None]
        if not vals:
            raise ValueError("sin valor")
        return {None: vals[0], "min": min(vals), "media": sum(vals) / len(vals)}[agregado]

    def rapidos(self):
        self.cpu.Update()
        if self.gpu:
            self.gpu.Update()
        out = {}
        for tag, clave, ag in (("PC1.CPU.temperature", "T", None), ("PC1.CPU.temperature.max", "Tmax", None),
                               ("PC1.CPU.tjmax.distance", "dist", "min"), ("PC1.CPU.power", "P", None),
                               ("PC1.CPU.load", "L", None), ("PC1.CPU.clock.pcore", "F", "media"), ("PC1.GPU.load", "G", None)):
            out[tag] = lambda c=clave, a=ag: self._v(self.s[c], a)
        return out

    @staticmethod
    def rpm(ctx):
        lenovo, metodo = ctx

        def leer():
            e = metodo.InParameters.SpawnInstance_()
            e.IDs = 0x04030001
            return float(lenovo.ExecMethod_("GetFeatureValue", e).value)
        return {"PC1.FAN1.rpm": leer}

    def lentos(self, ctx=None):
        for h in (self.ssd, self.ram, self.bat):
            if h is not None:
                h.Update()

        def corriente():
            s = self.s["I"][0]
            return (-1 if "Charge" in str(s.Name) and "Discharge" not in str(s.Name) else 1) * float(s.Value)

        def potencia_bat():
            s = self.s["BP"][0]
            return (-1 if "Charge" in str(s.Name) and "Discharge" not in str(s.Name) else 1) * float(s.Value)
        return {"PC1.SSD1.temperature": lambda: self._v(self.s["SSD"]), "PC1.RAM2.temperature": lambda: self._v(self.s["RAM"]),
                "PC1.BAT.voltage": lambda: self._v(self.s["V"]), "PC1.BAT.current": corriente, "PC1.BAT.power": potencia_bat,
                "PC1.POWER.source": origen_alimentacion, "PC1.POWER.mode": modo_energia,
                "PC1.CPU.powerlimit.command.feedback": limite_procesador}

    def cerrar(self):
        self.pc.Close()


class HiloLector(threading.Thread):
    """Lee un grupo de señales lentas con su propio periodo, para que el bucle de 1 s nunca tenga que esperarlas."""

    def __init__(self, nombre, periodo, leer, cola, parar, preparar=None, desfase=0.0):
        super().__init__(name=nombre, daemon=True)
        self.periodo, self.leer, self.cola, self.parar, self.preparar, self.desfase = periodo, leer, cola, parar, preparar, desfase

    def run(self):
        import pythoncom
        pythoncom.CoInitialize()
        ctx = None
        proximo = time.monotonic() + self.desfase
        while not self.parar.is_set():
            espera = proximo - time.monotonic()
            if espera > 0 and self.parar.wait(espera):
                break
            proximo += self.periodo
            ts, t = ahora_iso(), time.monotonic()
            try:
                if ctx is None and self.preparar:
                    ctx = self.preparar()
                lectores = self.leer(ctx)
            except Exception as e:
                logging.warning("hilo %s sin lectores, %s", self.name, e)
                ctx, lectores = None, {}
            for tag, f in lectores.items():
                try:
                    v = f()
                except Exception:
                    v = None
                self.cola.put((ts, t, tag, v))


# ------------------------------------------------------------------ calidad del dato
class Calidad:
    """Asigna Q y K a cada lectura (REQ-0082)."""

    def __init__(self):
        self.ultimo_ok = {}
        self.ultimo_valor = {}
        self.desde_cambio = {}

    def evaluar(self, tag, valor, carga, t):
        unidad, vmin, vmax, _ = CATALOGO[tag]
        if valor is None or (isinstance(valor, float) and not math.isfinite(valor)):
            k = K_NO_INIC if tag not in self.ultimo_ok else (K_OBSOLETO if t - self.ultimo_ok[tag] > 3 else K_OK)
            return None, 1, k
        self.ultimo_ok[tag] = t
        k = K_OK
        if isinstance(valor, list):           # señal con varios valores (núcleos), el rango se mira en los extremos
            nums = [x for x in valor if isinstance(x, (int, float))]
            alto, bajo = (max(nums), min(nums)) if nums else (None, None)
        else:
            alto = bajo = valor if isinstance(valor, (int, float)) else None
        if vmin is not None and alto is not None:
            margen = 0.1 * (vmax - vmin)
            if alto > vmax + margen:
                k = K_RANGO_SUP
            elif bajo < vmin - margen:
                k = K_RANGO_INF
        if tag in TEMPERATURAS:
            if self.ultimo_valor.get(tag) != valor:
                self.ultimo_valor[tag], self.desde_cambio[tag] = valor, t
            elif carga is not None and carga > 50 and t - self.desde_cambio.get(tag, t) >= 60:
                k = K_CONGELADO
        return valor, 0, k


# ------------------------------------------------------------------ bus
class Bus:
    def __init__(self, env, activo=True):
        self.activo = activo
        self.cli = None
        self.reenviando = False
        self.escritor = None
        BUFER.parent.mkdir(parents=True, exist_ok=True)
        if not activo:
            return
        import paho.mqtt.client as mqtt
        self.cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="gd-conector")
        self.cli.username_pw_set(env["MQTT_USER_CONECTOR"], env["MQTT_PASS_CONECTOR"])
        # última voluntad. Si el conector cae sin despedirse, el bus publica su estado como caído (ICD, secuencia de conexión)
        self.cli.will_set("gd/pc1/latido/conector", json.dumps({"ts": None, "seq": -1, "estado": "caido"}), qos=1, retain=False)
        self.cli.reconnect_delay_set(1, 30)
        self.parada = threading.Event()

        def al_conectar(c, u, f, rc, p=None):
            logging.info("conectado al bus (%s)", rc)
            c.subscribe([("gd/pc1/sistema/parada", 1), ("gd/pc1/sistema/parada/conector", 1), ("gd/pc1/cmd/powerlimit", 1)])

        def al_mensaje(c, u, m):
            if m.topic == "gd/pc1/cmd/powerlimit":
                if self.escritor is not None:
                    self.escritor.ordenes.put(m.payload)
                return
            logging.info("orden de parada recibida por %s", m.topic)   # parada ordenada (SDD, arranque y parada)
            self.parada.set()
        self.cli.on_connect = al_conectar
        self.cli.on_message = al_mensaje
        self.cli.on_disconnect = lambda c, u, f, rc, p=None: logging.warning("desconectado del bus (%s)", rc)
        self.cli.connect_async(env.get("MQTT_HOST", "127.0.0.1"), int(env.get("MQTT_PORT", 1883)), keepalive=15)
        self.cli.loop_start()

    def conectado(self):
        return self.cli is not None and self.cli.is_connected()

    def publicar(self, m):
        if self.conectado():
            self.cli.publish(f"gd/pc1/tag/{m['t']}", json.dumps(m, ensure_ascii=False), qos=0, retain=True)
        elif self.activo:
            with open(BUFER, "a", encoding="utf-8") as f:
                f.write(json.dumps(m, ensure_ascii=False) + "\n")

    def resultado(self, res):
        if self.conectado():
            self.cli.publish("gd/pc1/cmd/powerlimit/resultado", json.dumps(res, ensure_ascii=False), qos=1)

    def latido(self, seq, estado):
        if self.conectado():
            self.cli.publish("gd/pc1/latido/conector", json.dumps({"ts": ahora_iso(), "seq": seq, "estado": estado}), qos=0)

    def vaciar_bufer(self):
        """Reenvía en bloques de 500 lo guardado mientras el bus no estaba disponible."""
        if not (self.conectado() and BUFER.exists() and BUFER.stat().st_size > 0):
            return 0
        lineas = BUFER.read_text(encoding="utf-8").splitlines()
        BUFER.write_text("", encoding="utf-8")
        for i in range(0, len(lineas), 500):
            bloque = [json.loads(x) for x in lineas[i:i + 500] if x.strip()]
            self.cli.publish("gd/pc1/reenvio", json.dumps({"mensajes": bloque}, ensure_ascii=False), qos=1)
        return len(lineas)

    def cerrar(self):
        if self.cli:
            self.cli.loop_stop()
            self.cli.disconnect()


# ------------------------------------------------------------------ bucle principal
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--duracion", type=float, default=0, help="segundos de ejecución, 0 sin límite")
    ap.add_argument("--sin-bus", action="store_true", help="no publica, solo muestra (depuración)")
    ap.add_argument("--ver", action="store_true", help="muestra cada ciclo por pantalla")
    a = ap.parse_args()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    manejadores = [RotatingFileHandler(LOG, maxBytes=2_000_000, backupCount=5, encoding="utf-8")]
    if sys.stderr is not None:          # con pythonw (tarea programada) no hay consola
        manejadores.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s conector %(levelname)s %(message)s", handlers=manejadores)
    if not es_admin():
        logging.error("el conector necesita permisos de administrador (LibreHardwareMonitor, PawnIO y WMI de Lenovo)")
        sys.exit(2)
    # una sola instancia, para que la tarea programada y una ejecución manual no compitan por el bus
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = wintypes.HANDLE
    # Si otra instancia tiene el mutex se espera hasta 30 s, porque al reiniciar la anterior puede estar aún
    # cerrándose. Sin esta espera la nueva terminaba y la captura quedaba parada (22/11, 40 min sin datos).
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    for intento in range(16):
        _mutex = k32.CreateMutexW(None, False, "Global\\GemeloTermicoConector")  # noqa (se mantiene vivo hasta salir)
        if ctypes.get_last_error() != 183:   # ERROR_ALREADY_EXISTS
            break
        k32.CloseHandle(_mutex)
        if intento == 15:
            logging.error("ya hay un conector en marcha, esta instancia termina")
            sys.exit(3)
        time.sleep(2)
    logging.info("inicio, exclusión de EcoQoS %s, prioridad alta %s", excluir_ecoqos(), potencia.subir_prioridad())
    env = leer_env()
    sens = Sensores()
    cal = Calidad()
    bus = Bus(env, activo=not a.sin_bus)
    seq = {t: 0 for t in CATALOGO}
    # Las señales lentas se leen en hilos propios (ventilador por WMI cada 2 s, resto cada 5 s, incluido powercfg),
    # de modo que el bucle principal de 1 s solo lee la CPU y la gráfica y no se retrasa (REQ-0010).
    cola, parar = queue.Queue(), threading.Event()
    hilos = [HiloLector("rpm", 2.0, Sensores.rpm, cola, parar, preparar=Sensores.crear_wmi, desfase=0.3),
             HiloLector("lentos", 5.0, sens.lentos, cola, parar, desfase=0.6)]
    for h in hilos:
        h.start()
    if bus.cli is not None:
        bus.escritor = Escritor(bus, cola)
        bus.escritor.start()
    t0 = time.monotonic()
    ciclo = 0
    proximo = t0
    carga = None

    def emitir(tag, v, ts, t, fila):
        nonlocal carga
        if tag == "PC1.CPU.load" and v is not None:
            carga = v
        v, q, k = cal.evaluar(tag, v, carga, t)
        if isinstance(v, float):
            v = round(v, 3)
        seq[tag] += 1
        fila[tag] = v
        bus.publicar({"t": tag, "v": v, "q": q, "k": k, "ts": ts, "src": "real", "seq": seq[tag]})

    try:
        while (a.duracion <= 0 or time.monotonic() - t0 < a.duracion) and not (bus.cli and bus.parada.is_set()):
            t = time.monotonic()
            ts = ahora_iso()
            fila = {}
            for tag, leer in sens.rapidos().items():
                try:
                    v = leer()
                except Exception as e:
                    v = None
                    if ciclo % 60 == 0:
                        logging.warning("lectura fallida %s, %s", tag, e)
                emitir(tag, v, ts, t, fila)
            if ciclo % 2 == 0:                   # núcleos cada 2 s, de la lectura de la CPU que se acaba de hacer
                try:
                    v = sens.nucleos()
                except Exception as e:
                    v = None
                    if ciclo % 60 == 0:
                        logging.warning("lectura fallida de los núcleos, %s", e)
                emitir("PC1.CPU.cores.temperature", v, ts, t, fila)
            while True:                          # lo que hayan entregado los hilos de lectura lenta
                try:
                    ts_l, t_l, tag, v = cola.get_nowait()
                except queue.Empty:
                    break
                emitir(tag, v, ts_l, t_l, fila)
            bus.latido(ciclo, "leyendo")
            if ciclo % 10 == 0:
                n = bus.vaciar_bufer()
                if n:
                    logging.info("reenviados %d mensajes del búfer", n)
            if a.ver:
                print(ts, {k.replace("PC1.", ""): v for k, v in fila.items()}, flush=True)
            if ciclo % 300 == 0:
                logging.info("ciclo %d, bus %s, T=%s P=%s", ciclo, "conectado" if bus.conectado() else "sin conexión",
                             fila.get("PC1.CPU.temperature"), fila.get("PC1.CPU.power"))
            ciclo += 1
            proximo += 1.0                       # periodo de 1 s sin deriva (REQ-0010)
            espera = proximo - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            else:
                proximo = time.monotonic()
    except KeyboardInterrupt:
        pass
    finally:
        parar.set()
        if bus.escritor is not None:
            bus.escritor.ordenes.put(None)
        try:                                     # al parar se deja el valor de fábrica
            if limite_procesador() != 100:
                logging.info("límite restituido al 100 %% al parar, lectura %s", fijar_limite(100))
        except Exception as e:
            logging.error("no se pudo restituir el límite al parar, %s", e)
        logging.info("parada tras %d ciclos", ciclo)
        bus.latido(ciclo, "parado")
        bus.cerrar()
        sens.cerrar()


if __name__ == "__main__":
    main()
