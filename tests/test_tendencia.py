"""Mantenimiento predictivo de la refrigeración (src/diagnostico/tendencia.py, MOD-002, REQ-0060)."""
from datetime import datetime, timedelta, timezone

import pytest

import tendencia as td

T0 = datetime(2026, 11, 1, 12, tzinfo=timezone.utc)


def medidas(desvios, cada_dias=1.0):
    return [{"ts": (T0 + timedelta(days=i * cada_dias)).isoformat(), "desvio": d} for i, d in enumerate(desvios)]


def test_criterio_de_carga_sostenida():
    T, P, carga = [70.0] * 60, [22.0] * 60, [95.0] * 60
    assert td.estable(T, P, carga)
    assert not td.estable(T[:30], P[:30], carga[:30])                  # menos de 40 muestras
    assert not td.estable(T, P, [95.0] * 59 + [50.0])                   # la carga baja del 80 %
    assert not td.estable(T, [10.0, 34.0] * 30, carga)                  # potencia que oscila
    assert not td.estable([60.0] * 20 + [65.0] * 40, P, carga)          # temperatura que aún sube


def test_sin_datos():
    assert td.tendencia([])["estado"] == "sin_datos"


def test_pocas_medidas_o_pocos_dias():
    assert td.tendencia(medidas([0.01, 0.02, 0.0]))["estado"] == "sin_datos_suficientes"
    assert td.tendencia(medidas([0.0] * 6, cada_dias=0.2))["estado"] == "sin_datos_suficientes"


def test_refrigeracion_estable():
    r = td.tendencia(medidas([0.01, -0.01, 0.0, 0.01, -0.005, 0.0]))
    assert r["estado"] == "estable"


def test_degradacion_rapida_da_fecha_y_aviso():
    r = td.tendencia(medidas([0.0, 0.01, 0.02, 0.03, 0.04, 0.05]), ahora=T0 + timedelta(days=5))
    assert r["estado"] == "vigilar"
    assert r["dias_hasta_umbral"] == pytest.approx(10.0, abs=0.01)     # 1 % al día desde el 5 %, al 15 % en 10 días
    assert r["fecha_prevista"] == (T0 + timedelta(days=15)).date().isoformat()
    assert r["pendiente_pct_semana"] == pytest.approx(7.0)


def test_degradacion_lenta_queda_estable_con_fecha_lejana():
    r = td.tendencia(medidas([0.0, 0.001, 0.002, 0.003, 0.004, 0.005]))
    assert r["estado"] == "estable" and r["dias_hasta_umbral"] > 30


def test_umbral_superado_pide_mantenimiento():
    r = td.tendencia(medidas([0.10, 0.12, 0.14, 0.16, 0.18]), ahora=T0 + timedelta(days=4))
    assert r["estado"] == "mantenimiento"
