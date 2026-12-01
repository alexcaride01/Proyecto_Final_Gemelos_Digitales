"""Servicios de usuario en un solo proceso (contenedor gd-usuario). Alertas (UD-09), diagnóstico (UD-07) y escenarios (UD-10).

Los tres servicios eran contenedores separados. Con ocho contenedores la máquina virtual de WSL2 y Docker Desktop
consumían más del 3 % de la CPU que permite REQ-0110, así que los servicios ligeros comparten ahora un proceso (decisión
D-19 del diseño). Cada uno conserva su propio cliente del bus, con su usuario y su lista de control de acceso, su
latido con su nombre y su lógica sin cambios. Corren como hilos y, si uno falla, el proceso termina y Docker lo
reinicia, de modo que el diagnóstico de los demás servicios lo ve como una caída y no queda medio parado.
Uso. python src/usuario/servicio.py (en el contenedor gd-usuario)
"""
import importlib.util
import logging
import signal
import sys
import threading
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC / "comun"))
sys.path.insert(0, str(SRC / "modelo"))
import gdbus  # noqa: E402


def cargar(nombre):
    """Importa src/<nombre>/servicio.py con un nombre propio (los tres módulos se llaman servicio.py)."""
    spec = importlib.util.spec_from_file_location(f"servicio_{nombre}", SRC / nombre / "servicio.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    gdbus.configurar_log("usuario")
    servicios = {"alertas": cargar("alertas").Alertas(), "diagnostico": cargar("diagnostico").Diagnostico(),
                 "escenarios": cargar("escenarios").Escenarios()}
    fallo = threading.Event()

    def parar(*_):
        for s in servicios.values():
            s.bus.parada.set()
    signal.signal(signal.SIGTERM, parar)
    signal.signal(signal.SIGINT, parar)

    def correr(nombre, s):
        try:
            s.ejecutar()
        except Exception:
            logging.exception("el servicio %s ha fallado, se para el proceso para que Docker lo reinicie", nombre)
            fallo.set()
            parar()
    hilos = [threading.Thread(target=correr, args=(n, s), name=n, daemon=True) for n, s in servicios.items()]
    for h in hilos:
        h.start()
    logging.info("servicios de usuario en marcha, %s", ", ".join(servicios))
    for h in hilos:
        h.join()
    sys.exit(1 if fallo.is_set() else 0)


if __name__ == "__main__":
    main()
