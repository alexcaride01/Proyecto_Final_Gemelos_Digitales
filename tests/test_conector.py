"""Conector (src/captura/conector.py, UD-01). Lista blanca de escritura (REQ-0013) y calidad del dato V/Q/K (REQ-0082).
No se cargan LibreHardwareMonitor ni la WMI, solo la lógica que decide qué se escribe y cómo se califica cada lectura."""
import json
import queue
from datetime import datetime, timedelta, timezone

import pytest

from conftest import cargar

con = cargar("src/captura/conector.py", "conector")


def orden(v, hace_s=0.0, **extra):
    ts = (datetime.now(timezone.utc) - timedelta(seconds=hace_s)).isoformat().replace("+00:00", "Z")
    return json.dumps({"v": v, "id": "x1", "ts": ts, **extra})


@pytest.fixture
def escritor():
    class Bus:
        def __init__(self):
            self.resultados = []

        def resultado(self, r):
            self.resultados.append(r)
    return con.Escritor(Bus(), queue.Queue())


@pytest.mark.parametrize("v", [60, 75, 99, 100])
def test_acepta_la_lista_blanca(escritor, v):
    assert escritor.validar(orden(v))[0] == v


@pytest.mark.parametrize("v, motivo", [(59, "lista blanca"), (101, "lista blanca"), (0, "lista blanca"), (60.5, "no entero"),
                                       (True, "no entero"), ("90", "no entero"), (None, "no entero")])
def test_rechaza_lo_que_no_esta_en_la_lista(escritor, v, motivo):
    valor, _, texto = escritor.validar(orden(v))
    assert valor is None and motivo in texto


def test_rechaza_una_orden_caducada(escritor):
    valor, _, texto = escritor.validar(orden(90, hace_s=15))
    assert valor is None and "caducada" in texto


@pytest.mark.parametrize("carga", ["no es json", "{}", json.dumps({"v": 90})])
def test_rechaza_mensajes_mal_formados(escritor, carga):
    assert escritor.validar(carga)[0] is None


def test_fijar_limite_no_escribe_fuera_de_la_lista(monkeypatch):
    for v in (50, 101):
        with pytest.raises(ValueError):
            con.fijar_limite(v)         # falla antes de llegar a la API de energía (bloqueada en conftest)


def test_el_escritor_aplica_y_confirma(escritor, monkeypatch):
    escritas = []
    monkeypatch.setattr(con, "fijar_limite", lambda v: escritas.append(v) or float(v))
    escritor.start()
    escritor.ordenes.put(orden(99))
    escritor.ordenes.put(orden(40))
    escritor.ordenes.put(None)
    escritor.join(5)
    r_ok, r_mal = escritor.bus.resultados
    assert escritas == [99]                                     # la orden fuera de la lista no llega a escribirse
    assert r_ok["ok"] and r_ok["aplicado"] == 99 and not r_mal["ok"] and r_mal["aplicado"] is None
    assert escritor.cola_salida.get_nowait()[2:] == ("PC1.CPU.powerlimit.command.feedback", 99.0)


@pytest.fixture
def calidad():
    return con.Calidad()


def test_valor_correcto(calidad):
    assert calidad.evaluar("PC1.CPU.temperature", 55.0, 30, 0.0) == (55.0, 0, con.K_OK)


@pytest.mark.parametrize("valor, k", [(120.0, con.K_RANGO_SUP), (-15.0, con.K_RANGO_INF), (110.0, con.K_OK)])
def test_fuera_de_rango_con_margen_del_10(calidad, valor, k):
    assert calidad.evaluar("PC1.CPU.temperature", valor, 30, 0.0)[2] == k


def test_sin_dato(calidad):
    assert calidad.evaluar("PC1.CPU.power", None, 30, 0.0) == (None, 1, con.K_NO_INIC)
    calidad.evaluar("PC1.CPU.power", 10.0, 30, 1.0)
    assert calidad.evaluar("PC1.CPU.power", None, 30, 2.0)[1:] == (1, con.K_OK)
    assert calidad.evaluar("PC1.CPU.power", float("nan"), 30, 9.0)[1:] == (1, con.K_OBSOLETO)


def test_temperatura_congelada_con_carga(calidad):
    for t in range(0, 61, 5):
        _, _, k = calidad.evaluar("PC1.CPU.temperature", 70.0, 90, float(t))
    assert k == con.K_CONGELADO
    otra = con.Calidad()
    for t in range(0, 61, 5):
        _, _, k = otra.evaluar("PC1.CPU.temperature", 70.0, 10, float(t))   # en reposo es normal que no cambie
    assert k == con.K_OK


def test_nucleos_se_evaluan_por_los_extremos(calidad):
    assert calidad.evaluar("PC1.CPU.cores.temperature", [50.0] * 9 + [130.0], 30, 0.0)[2] == con.K_RANGO_SUP
    assert calidad.evaluar("PC1.CPU.cores.temperature", [50.0] * 10, 30, 1.0)[2] == con.K_OK
