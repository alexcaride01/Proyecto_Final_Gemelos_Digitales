"""Vigilante del gemelo (UD-02). Proceso nativo e independiente que garantiza la vuelta a fábrica (REQ-0080, REQ-0081).

Solo puede escribir un valor, el 100 % de PROCTHROTTLEMAX (lista blanca de un elemento, decisión D-06).
- Al arrancar deja el límite al 100 %, porque el valor sobrevive a los reinicios (REQ-0081).
- Si el límite no está al 100 % y el control o el conector dejan de emitir su latido durante 3,5 s, publican su
  última voluntad (caído) o el bus no está disponible, lo devuelve al 100 % (REQ-0080, menos de 5 s).
- Mientras el fallo dura vuelve a comprobar el límite cada 5 s. Sin fallo no toca nada, porque los cambios del
  control son legítimos. Al recibir la orden de parada también deja el 100 % antes de salir.
Publica su latido en gd/pc1/latido/vigilante y cada restitución en gd/pc1/evento/vigilante y en su registro.
Uso (como administrador o SYSTEM). .venv\\Scripts\\python.exe src\\control\\vigilante.py
Para actualizarlo sin UAC se publica gd/pc1/sistema/parada/vigilante con {"motivo": "reinicio"}. Deja el 100 %, sale
con código 1 y la tarea programada lo relanza al minuto.
"""
import ctypes
import json
import logging
import sys
import threading
import time
from ctypes import wintypes
from logging.handlers import RotatingFileHandler
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402
import potencia  # noqa: E402

LOG = RAIZ / "data" / "logs" / "vigilante.log"
SIN_LATIDO_S = 3.5
VIGILADOS = ("control", "conector")


def leer_limite():
    """Con cargador y con batería, por la API de energía (powercfg.exe se colgaba con la CPU saturada, 24/11)."""
    return potencia.leer_limite()


def restituir():
    """Única escritura permitida, el valor de fábrica del 100 % con cargador y con batería."""
    return potencia.escribir_limite(100)


def excluir_ecoqos():
    class PPT(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    p = PPT(1, 1, 0)
    return bool(k32.SetProcessInformation(k32.GetCurrentProcess(), 4, ctypes.byref(p), ctypes.sizeof(p)))


class Vigilante:
    def __init__(self):
        self.latidos = {s: (None, None) for s in VIGILADOS}     # servicio, (monotonic, estado)
        self.lock = threading.Lock()
        self.t_bus_caido = None
        self.bus = gdbus.Servicio("vigilante", "VIGILANTE", {f"gd/pc1/latido/{s}": self.al_latido for s in VIGILADOS})
        self.restituciones = 0

    def al_latido(self, tema, d):
        with self.lock:
            self.latidos[tema.rsplit("/", 1)[1]] = (time.monotonic(), d.get("estado"))

    def fallo(self):
        """Motivo por el que el gemelo no puede sostener un límite distinto del de fábrica, o None."""
        ahora = time.monotonic()
        if not self.bus.conectado():
            self.t_bus_caido = self.t_bus_caido or ahora
            if ahora - self.t_bus_caido > SIN_LATIDO_S:
                return "bus no disponible"
            return None
        self.t_bus_caido = None
        with self.lock:
            for s, (t, estado) in self.latidos.items():
                if t is None:
                    return f"sin latido del {s} desde el arranque"
                if estado in ("caido", "parado"):
                    return f"{s} {estado}"
                if ahora - t > SIN_LATIDO_S:
                    return f"{s} sin latido durante {ahora - t:.1f} s"
        return None

    def comprobar(self, motivo):
        ac, dc = leer_limite()
        if ac == 100 and dc == 100:
            return False
        t0 = time.perf_counter()
        nuevo = restituir()
        ms = round((time.perf_counter() - t0) * 1000)
        self.restituciones += 1
        ev = {"ts": gdbus.ahora_iso(), "antes": [ac, dc], "despues": list(nuevo), "motivo": motivo, "ms": ms}
        logging.warning("límite restituido al 100 %%, %s", ev)
        if self.bus.conectado():
            self.bus.publicar("gd/pc1/evento/vigilante", ev)
            self.bus.alerta("aviso", "VIG-RESTITUCION", f"El vigilante devolvió el límite al 100 % ({motivo})", **ev)
        return True

    def ejecutar(self):
        logging.info("inicio, exclusión de EcoQoS %s, prioridad alta %s", excluir_ecoqos(), potencia.subir_prioridad())
        self.comprobar("arranque del vigilante (REQ-0081)")      # antes incluso de conectar al bus
        self.bus.arrancar()
        time.sleep(SIN_LATIDO_S + 0.5)                            # deja llegar los primeros latidos
        ciclo, t_rutina, motivo_ant = 0, 0.0, None
        while not self.bus.parada.wait(0.5):
            motivo = self.fallo()
            ahora = time.monotonic()
            try:
                # solo con fallo, al aparecer se comprueba al instante y mientras dura cada 5 s
                if motivo and (not motivo_ant or ahora - t_rutina > 5):
                    t_rutina = ahora
                    self.comprobar(motivo)
            except Exception:
                logging.exception("error al comprobar el límite")
            motivo_ant = motivo
            if ciclo % 2 == 0 and self.bus.conectado():
                self.bus.latido(ciclo // 2, "vigilando" if not motivo else "gemelo_detenido", restituciones=self.restituciones)
            if ciclo % 1200 == 0:
                logging.info("ciclo %d, %s, restituciones %d", ciclo // 2, motivo or "todo en marcha", self.restituciones)
            ciclo += 1
        try:
            self.comprobar("parada del vigilante")
        finally:
            self.bus.cerrar()


def main():
    LOG.parent.mkdir(parents=True, exist_ok=True)
    manejadores = [RotatingFileHandler(LOG, maxBytes=1_000_000, backupCount=3, encoding="utf-8")]
    if sys.stderr is not None:
        manejadores.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s vigilante %(levelname)s %(message)s", handlers=manejadores)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = wintypes.HANDLE
    _mutex = k32.CreateMutexW(None, False, "Global\\GemeloTermicoVigilante")  # noqa
    if ctypes.get_last_error() == 183:
        logging.error("ya hay un vigilante en marcha")
        sys.exit(3)
    v = Vigilante()
    v.ejecutar()
    if v.bus.motivo_parada == "reinicio":
        # código de error a propósito, el Programador de tareas lo vuelve a lanzar al minuto (actualizar sin UAC)
        logging.info("salida para reinicio, la tarea lo relanzará en 1 minuto")
        sys.exit(1)


if __name__ == "__main__":
    main()
