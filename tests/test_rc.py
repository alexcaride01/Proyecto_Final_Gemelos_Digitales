"""MOD-001 (src/modelo/rc.py). Física del circuito, política de turbo, tabla de escalones, predictor y fantasma."""
import math

import numpy as np
import pytest

import rc


@pytest.fixture(scope="module")
def p():
    return rc.Parametros.cargar()


def equilibrio(c, P, rpm, Ta):
    A, B = c.continuas(rpm)
    return -np.linalg.solve(A, B @ np.array([P, Ta]))


def test_carga_la_ultima_version(p):
    assert p.version == "v1.2" and p.nodos == 3 and p.lim_ley == "sin_turbo"


def test_equilibrio_es_ambiente_mas_potencia_por_resistencia(p):
    c = rc.Circuito(p)
    for P, rpm in ((10, 2100), (25, 2600), (40, 4000)):
        assert equilibrio(c, P, rpm, p.Ta)[0] == pytest.approx(p.Ta + P * p.r_total(rpm), abs=1e-6)


def test_mas_rpm_enfria_mas(p):
    c = rc.Circuito(p)
    assert equilibrio(c, 25, 4000, p.Ta)[0] < equilibrio(c, 25, 2600, p.Ta)[0] < equilibrio(c, 25, 2100, p.Ta)[0]


def test_la_discretizacion_no_depende_del_paso(p):
    c = rc.Circuito(p)
    x0 = c.equilibrio_desde_chip(60.0, 10.0)
    uno = c.paso(x0, 30.0, 2600, p.Ta, 1.0)
    dos = c.paso(c.paso(x0, 30.0, 2600, p.Ta, 0.5), 30.0, 2600, p.Ta, 0.5)
    assert np.allclose(uno, dos, atol=1e-9)


def test_simulacion_libre_llega_al_equilibrio(p):
    c = rc.Circuito(p)
    T = c.simular(np.full(4000, 20.0), np.full(4000, 2600.0), Tj0=45.0)
    assert T[-1] == pytest.approx(p.Ta + 20 * p.r_total(2600), abs=0.1)
    assert np.all(np.diff(T) > -1e-9)        # calentamiento monótono con potencia constante


@pytest.mark.parametrize("L, minimo, esperado", [(100, 60, 99), (99, 60, 90), (90, 60, 80), (70, 60, 60), (60, 60, 60),
                                                 (99, 95, 95), (100, 100, 100)])
def test_escalon_abajo(L, minimo, esperado):
    assert rc.escalon_abajo(L, minimo) == esperado


@pytest.mark.parametrize("L, esperado", [(60, 70), (90, 99), (99, 100), (100, 100), (95, 99)])
def test_escalon_arriba(L, esperado):
    assert rc.escalon_arriba(L) == esperado


def test_la_tabla_empieza_por_el_99():
    assert rc.ESCALONES_LIMITE[:2] == (100, 99) and min(rc.ESCALONES_LIMITE) == 60


def test_turbo_y_despues_PL1(p):
    pol = rc.PoliticaPotencia(p, P0=6.0)
    for _ in range(5):
        pol.actualizar(45.0)
    proy = pol.proyectar(400, demanda=45.0)
    assert proy[0] == 45.0                       # al empezar hay presupuesto de turbo
    assert proy[-1] == pytest.approx(p.PL1)      # al agotarse queda en el límite sostenido
    assert 0 < pol.segundos_de_turbo(45.0) < 400


def test_sin_turbo_por_debajo_del_100(p):
    pol = rc.PoliticaPotencia(p, P0=6.0)
    proy = pol.proyectar(10, demanda=45.0, limites=np.full(10, 90.0))
    assert np.allclose(proy, p.PL1 * 0.90)       # sin turbo, la frecuencia queda en el 90 % de la base
    con_gpu = pol.proyectar(10, demanda=45.0, limites=np.full(10, 90.0), fija=5.0)
    assert np.allclose(con_gpu, 5.0 + (p.PL1 - 5.0) * 0.90)   # la gráfica integrada no se limita (v1.2)


def test_reposo_no_tiene_segundos_de_turbo(p):
    pol = rc.PoliticaPotencia(p, P0=6.0)
    assert math.isinf(pol.segundos_de_turbo(10.0))


def alimentar(pr, c, x, P, n, rpm=2600.0):
    """Datos sintéticos generados con el propio circuito, la medida es el chip redondeado como el sensor."""
    for _ in range(n):
        x = c.paso(x, P, rpm, pr.p.Ta)
        pr.actualizar(round(float(x[0])), P, rpm, gpu=0.0, carga=50.0)
    return x


def test_predice_su_propia_fisica_a_30_s(p):
    pr = rc.Predictor(p, ventilador=False)
    c = rc.Circuito(p)
    x = c.equilibrio_desde_chip(50.0, 8.0)
    x = alimentar(pr, c, x, 8.0, 200)
    x = alimentar(pr, c, x, 20.0, 20)            # escalón moderado, por debajo de PL1
    pred = pr.prever().T30
    futuro = x.copy()
    for _ in range(30):
        futuro = c.paso(futuro, 20.0, 2600.0, p.Ta)
    assert pred == pytest.approx(futuro[0], abs=1.5)


def test_un_limite_baja_el_pico_previsto(p):
    pr = rc.Predictor(p, ventilador=False)
    c = rc.Circuito(p)
    x = alimentar(pr, c, c.equilibrio_desde_chip(50.0, 8.0), 8.0, 100)
    alimentar(pr, c, x, 42.0, 8)                 # empieza un turbo
    libre = pr.prever()
    limitado = pr.prever(limite_hipotetico=99)
    assert limitado.Tmax30 < libre.Tmax30 - 3


def test_descarta_la_realimentacion_caducada(p):
    """D-23. Una lectura del 100 % que llega justo después de ordenar el 99 % no se toma por buena."""
    pr = rc.Predictor(p, ventilador=False)
    c = rc.Circuito(p)
    alimentar(pr, c, c.equilibrio_desde_chip(60.0, 30.0), 30.0, 30)
    pr.orden(99)
    pr.realimentacion(100)
    assert pr.L_pend == 99
    alimentar(pr, c, c.equilibrio_desde_chip(60.0, 25.0), 24.0, 3)
    pr.realimentacion(100)                       # sigue siendo menos de 6 s después de la orden
    assert pr.L_ef == 99
    assert pr.dem_memo is not None               # la demanda de antes de limitar sigue recordada


def test_fantasma_igual_a_la_medida_sin_limitar(p):
    pr = rc.Predictor(p, ventilador=False)
    f = rc.Fantasma(p)
    c = rc.Circuito(p)
    x = c.equilibrio_desde_chip(55.0, 10.0)
    for _ in range(60):
        x = c.paso(x, 30.0, 2600.0, p.Ta)
        T = round(float(x[0]))
        pr.actualizar(T, 30.0, 2600.0)
        assert f.actualizar(pr, T, 30.0) == T


def test_un_limite_mas_bajo_nunca_prevé_un_pico_mayor(p):
    """La estrategia predictiva del control supone que el pico previsto crece con el límite."""
    pr = rc.Predictor(p, ventilador=False)
    c = rc.Circuito(p)
    x = alimentar(pr, c, c.equilibrio_desde_chip(50.0, 8.0), 8.0, 100)
    alimentar(pr, c, x, 40.0, 10)
    picos = [max(pr.prever(limite_hipotetico=L).T30, pr.prever(limite_hipotetico=L).Tmax30) for L in rc.ESCALONES_LIMITE]
    assert all(a >= b - 1e-6 for a, b in zip(picos, picos[1:]))
