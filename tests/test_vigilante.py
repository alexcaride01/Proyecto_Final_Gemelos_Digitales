"""Vigilante (src/control/vigilante.py, UD-02). Detección de fallos y vuelta a fábrica (REQ-0080 y REQ-0081)."""
import time

import pytest

from conftest import cargar

vig = cargar("src/control/vigilante.py", "vigilante")


@pytest.fixture
def v(bus_falso, monkeypatch):
    escrituras = []
    monkeypatch.setattr(vig, "restituir", lambda: escrituras.append(100) or (100, 100))
    obj = vig.Vigilante()
    obj.escrituras = escrituras
    return obj


def vivos(v, hace=0.0, estado="activo"):
    for s in vig.VIGILADOS:
        v.latidos[s] = (time.monotonic() - hace, estado)


def test_sin_latidos_desde_el_arranque(v):
    assert "desde el arranque" in v.fallo()


def test_todo_en_marcha(v):
    vivos(v)
    assert v.fallo() is None


def test_servicio_caido_por_ultima_voluntad(v):
    vivos(v)
    v.al_latido("gd/pc1/latido/control", {"estado": "caido"})
    assert v.fallo() == "control caido"


def test_latido_antiguo(v):
    vivos(v)
    v.latidos["conector"] = (time.monotonic() - (vig.SIN_LATIDO_S + 0.5), "activo")
    assert "conector sin latido" in v.fallo()


def test_bus_caido_tras_el_plazo(v):
    vivos(v)
    v.bus.esta_conectado = False
    assert v.fallo() is None                         # al principio puede ser un corte breve
    v.t_bus_caido = time.monotonic() - (vig.SIN_LATIDO_S + 0.5)
    assert v.fallo() == "bus no disponible"


def test_no_escribe_si_ya_esta_al_100(v, monkeypatch):
    monkeypatch.setattr(vig, "leer_limite", lambda: (100, 100))
    assert v.comprobar("prueba") is False and v.escrituras == []


@pytest.mark.parametrize("leido", [(90, 90), (100, 80), (60, 100)])
def test_restituye_si_alguna_clase_esta_limitada(v, monkeypatch, leido):
    monkeypatch.setattr(vig, "leer_limite", lambda: leido)
    assert v.comprobar("control sin latido") is True
    assert v.escrituras == [100] and v.restituciones == 1
    assert any(t == "gd/pc1/evento/vigilante" for t, _ in v.bus.publicados)
    assert any(c == "VIG-RESTITUCION" for _, c, _ in v.bus.alertas)


def test_restituir_solo_escribe_el_100(monkeypatch):
    escrito = []
    monkeypatch.setattr(vig.potencia, "escribir_limite", lambda x: escrito.append(x) or (x, x))
    vig.restituir()
    assert escrito == [100]
