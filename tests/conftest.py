"""Ajustes comunes de las pruebas automáticas del gemelo (pytest).

Seguridad del hardware. Ninguna prueba puede escribir el estado máximo del procesador real. La fixture automática
bloquear_hardware sustituye potencia.escribir_limite y la DLL de energía por objetos que fallan si se usan, de modo que
un error en una prueba no puede dejar el equipo limitado.
Bus. FakeBus sustituye a gdbus.Servicio y solo apunta lo que se publica, sin conectarse a Mosquitto.
Los servicios se cargan por ruta (cargar), porque varios ficheros se llaman servicio.py.
"""
import importlib.util
import sys
import threading
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
for sub in ("comun", "modelo", "diagnostico", "infra"):
    sys.path.insert(0, str(RAIZ / "src" / sub))

import gdbus  # noqa: E402
import potencia  # noqa: E402


class HardwareBloqueado:
    def __getattr__(self, nombre):
        raise AssertionError(f"una prueba ha intentado usar la API de energía real ({nombre})")


def _escritura_prohibida(*a, **k):
    raise AssertionError("una prueba ha intentado escribir el límite real del procesador")


@pytest.fixture(autouse=True)
def bloquear_hardware(monkeypatch):
    monkeypatch.setattr(potencia, "escribir_limite", _escritura_prohibida)
    monkeypatch.setattr(potencia, "_pp", HardwareBloqueado())
    monkeypatch.setattr(potencia, "leer_limite", lambda: (100, 100))


class FakeBus:
    """Sustituto de gdbus.Servicio sin red. Guarda (tema, datos) de cada publicación."""
    ultimo = None

    def __init__(self, nombre, usuario_env=None, suscripciones=None, env=None):
        self.nombre, self.suscripciones = nombre, suscripciones or {}
        self.publicados, self.tags, self.alertas, self.latidos = [], [], [], []
        self.parada = threading.Event()
        self.esta_conectado = True
        FakeBus.ultimo = self

    def arrancar(self):
        pass

    def conectado(self):
        return self.esta_conectado

    def publicar(self, tema, d, qos=1, retenido=False):
        self.publicados.append((tema, d))

    def tag(self, t, v, ts=None, src="real", q=0, k=0, retenido=True):
        self.tags.append((t, v, src))

    def latido(self, seq, estado, **extra):
        self.latidos.append((seq, estado))

    def alerta(self, nivel, codigo, texto, **extra):
        self.alertas.append((nivel, codigo, texto))

    def cerrar(self, estado="parado"):
        pass

    def temas(self, prefijo):
        return [d for t, d in self.publicados if t == prefijo]


@pytest.fixture
def bus_falso(monkeypatch):
    monkeypatch.setattr(gdbus, "Servicio", FakeBus)
    return FakeBus


def cargar(ruta_relativa, nombre):
    """Importa un fichero de src por su ruta con un nombre único."""
    if nombre in sys.modules:
        return sys.modules[nombre]
    spec = importlib.util.spec_from_file_location(nombre, RAIZ / ruta_relativa)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod
