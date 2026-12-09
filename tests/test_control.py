"""Regla de control (src/control/servicio.py, UD-08). REQ-0030, 0031, 0033, 0034, 0035, 0083 y D-23."""
import json
import sqlite3
import time

import pytest

from conftest import cargar

ctl_mod = cargar("src/control/servicio.py", "control_servicio")
REAL, SIM = "gd/pc1/cmd/powerlimit", "gd/pc1/sim/cmd/powerlimit"


@pytest.fixture
def control(bus_falso, tmp_path, monkeypatch):
    monkeypatch.setattr(ctl_mod, "DB", tmp_path / "eventos.sqlite")
    c = ctl_mod.Control()
    c.limite = 100
    return c


def datos(c, T, T30, pico=None, subir=None, estado="ok", src="real"):
    ahora = time.monotonic()
    c.src = src
    c.v["PC1.CPU.temperature"] = (T, ahora, 0)
    c.v["GD.PC1.temperature.forecast30"] = (T30, ahora, 0)
    c.v["GD.PC1.model.estado"] = (estado, ahora, 0)
    if pico is not None:
        c.v["GD.PC1.temperature.max30"] = (pico, ahora, 0)
    if subir is not None:
        c.v["GD.PC1.temperature.forecast30.subir"] = (subir, ahora, 0)


def ordenes(c, tema=REAL):
    return [d["v"] for d in c.bus.temas(tema)]


def test_baja_al_99_por_el_pico_previsto(control):
    datos(control, T=75, T30=80, pico=89)              # T30 por debajo de 88, pero el pico a 30 s lo supera
    assert control.decidir() == ("actuando", 99)
    assert ordenes(control) == [99]


def test_no_actua_por_debajo_del_umbral(control):
    datos(control, T=70, T30=85, pico=87.9)
    assert control.decidir() == ("vigilando", None)
    assert ordenes(control) == []


def test_la_segunda_bajada_espera_el_intervalo(control):
    control.limite = 99
    control.t_cambio = time.monotonic() - 5
    datos(control, T=88, T30=90)
    assert control.decidir()[0] == "limitando" and ordenes(control) == []
    control.t_cambio = time.monotonic() - 25
    assert control.decidir() == ("actuando", 90)


def test_nunca_baja_del_minimo_y_avisa(control):
    control.limite = 60
    control.t_cambio = time.monotonic() - 60
    datos(control, T=91, T30=93)
    assert control.decidir()[1] is None and ordenes(control) == []
    assert any(c == "CTL-MINIMO" for _, c, _ in control.bus.alertas)      # REQ-0034


def test_solo_sube_si_el_escalon_superior_es_seguro(control):
    control.limite = 99
    control.t_cambio = time.monotonic() - 60
    datos(control, T=70, T30=72, pico=74, subir=86)     # con el turbo de vuelta el pico pasaría de 83
    assert control.decidir()[1] is None
    datos(control, T=70, T30=72, pico=74, subir=80)
    assert control.decidir() == ("actuando", 100)


def test_no_sube_antes_del_intervalo(control):
    control.limite = 90
    control.t_cambio = time.monotonic() - 10
    datos(control, T=60, T30=60, subir=70)
    assert control.decidir()[1] is None


def test_en_recomendacion_no_da_ordenes(control):
    control.cfg["modo"] = "recomendacion"
    datos(control, T=80, T30=90)
    assert control.decidir() == ("recomendando", 99)
    assert ordenes(control) == []


def test_apagado_vuelve_a_fabrica(control):
    control.limite = 90
    control.cfg["modo"] = "apagado"
    datos(control, T=80, T30=90)
    assert control.decidir()[0] == "apagado"
    assert ordenes(control) == [100]


def test_sin_datos_vuelve_a_fabrica(control):
    control.limite = 90                                 # ningún dato de temperatura en 30 s
    assert control.decidir()[0] == "sin_datos"
    assert ordenes(control) == [100]


def test_modelo_en_alarma_vuelve_a_fabrica(control):
    control.limite = 90
    datos(control, T=80, T30=90, estado="alarma")
    assert control.decidir()[0] == "modelo_en_alarma"
    assert ordenes(control) == [100]


def test_datos_obsoletos_no_decide(control):
    datos(control, T=80, T30=90)
    control.v["GD.PC1.temperature.forecast30"] = (90, time.monotonic() - 10, 0)   # predicción de hace 10 s
    assert control.decidir() == ("datos_obsoletos", None)                         # REQ-0083
    assert ordenes(control) == []


def test_con_el_simulador_ordena_al_activo_virtual(control):
    datos(control, T=80, T30=90, src="sim")
    control.decidir()
    assert ordenes(control, SIM) == [99] and ordenes(control, REAL) == []


def test_rechaza_configuracion_fuera_de_rango(control):
    control.al_config("gd/pc1/config", {"control": {"modo": "turbo", "T_obj": 120, "minimo": 40, "intervalo": 30}})
    assert control.cfg["modo"] == "automatico" and control.cfg["T_obj"] == 90 and control.cfg["minimo"] == 60
    assert control.cfg["intervalo"] == 30


def test_ignora_la_realimentacion_caducada(control):
    """D-23. Una lectura del 100 % tomada antes de aplicar la orden no deshace el límite."""
    datos(control, T=75, T30=90)
    control.decidir()
    orden = control.bus.temas(REAL)[-1]
    control.al_resultado("r", {"id": orden["id"], "ok": True, "aplicado": 99, "ms": 50})   # confirmación del conector
    assert control.limite == 99
    control.al_tag("t", {"t": "PC1.CPU.powerlimit.command.feedback", "v": 100})        # lectura tomada antes de la orden
    assert control.limite == 99
    control.t_cambio = time.monotonic() - 7
    control.al_tag("t", {"t": "PC1.CPU.powerlimit.command.feedback", "v": 100})
    assert control.limite == 100


def test_cada_orden_queda_registrada_con_su_contexto(control):
    datos(control, T=75, T30=80, pico=89)
    control.decidir()
    control.registrar.vaciar()
    fila = sqlite3.connect(ctl_mod.DB).execute("select anterior, nuevo, contexto from cambios").fetchone()
    ctx = json.loads(fila[2])
    assert fila[:2] == (100, 99) and ctx["regla"] == "bajar" and ctx["umbral_bajar"] == 88 and ctx["primera"] is True


def test_la_orden_no_espera_al_disco(control):
    """09/12. Con la CPU al 100 % el commit en la carpeta montada tardaba hasta 2,8 s y cortaba el latido del control."""
    class Lenta:
        def execute(self, *a):
            time.sleep(0.5)

        def commit(self):
            time.sleep(0.5)

    control.registrar = ctl_mod.EscritorDB(Lenta())
    datos(control, T=75, T30=90)
    t0 = time.monotonic()
    control.decidir()
    control.al_resultado("r", {"id": "x", "ok": True, "aplicado": 99, "ms": 50})
    assert time.monotonic() - t0 < 0.2 and ordenes(control) == [99]


def test_el_resultado_se_guarda_en_la_fila_de_su_orden(control):
    datos(control, T=75, T30=90)
    control.decidir()
    orden = control.bus.temas(REAL)[-1]
    control.al_resultado("r", {"id": orden["id"], "ok": True, "aplicado": 99, "ms": 57})
    control.registrar.vaciar()
    fila = sqlite3.connect(ctl_mod.DB).execute("select nuevo, ok, ms from cambios where id = ?", (orden["id"],)).fetchone()
    assert fila == (99, 1, 57)


# ---------------------------------------------------------------- estrategia predictiva (02/12)
def picos(control, **por_limite):
    control.v["GD.PC1.temperature.max30.limites"] = ({str(k): v for k, v in por_limite.items()}, time.monotonic(), 0)


def predictivo(control):
    control.cfg["estrategia"] = "predictivo"
    return control


def test_predictivo_elige_el_limite_mas_alto_seguro(control):
    predictivo(control)
    datos(control, T=80, T30=86, pico=90)
    picos(control, **{"100": 90.0, "99": 87.5, "90": 84.0, "80": 80.0, "70": 76.0, "60": 72.0})
    assert control.decidir() == ("actuando", 99)
    ctx = control.bus.temas("gd/pc1/evento/control")[-1]["contexto"]
    assert ctx["regla"] == "predictivo" and ctx["objetivo"] == 99 and ctx["sentido"] == "bajar"


def test_predictivo_salta_varios_escalones_si_hace_falta(control):
    predictivo(control)
    datos(control, T=85, T30=90, pico=93)
    picos(control, **{"100": 93.0, "99": 89.0, "90": 88.5, "80": 86.0, "70": 82.0, "60": 78.0})
    assert control.decidir() == ("actuando", 80)            # con reglas iría al 99 y esperaría 20 s


def test_predictivo_sube_directo_al_100_cuando_es_seguro(control):
    predictivo(control)
    control.limite = 80
    control.t_cambio = time.monotonic() - 30
    datos(control, T=65, T30=66, pico=67)
    picos(control, **{"100": 82.0, "99": 75.0, "90": 72.0, "80": 68.0, "70": 66.0, "60": 64.0})
    assert control.decidir() == ("actuando", 100)            # con reglas subiría al 90


def test_predictivo_respeta_la_histeresis_al_subir(control):
    predictivo(control)
    control.limite = 99
    control.t_cambio = time.monotonic() - 30
    datos(control, T=75, T30=78, pico=80)
    picos(control, **{"100": 85.0, "99": 80.0, "90": 77.0, "80": 74.0, "70": 71.0, "60": 68.0})
    assert control.decidir()[1] is None                      # 85 está bajo 88 pero no bajo 83, se queda


def test_predictivo_respeta_el_intervalo_y_el_minimo(control):
    predictivo(control)
    control.cfg["minimo"] = 80
    control.limite = 99
    control.t_cambio = time.monotonic() - 5
    datos(control, T=88, T30=92, pico=95)
    picos(control, **{"100": 96.0, "99": 94.0, "90": 92.0, "80": 90.0, "70": 86.0, "60": 82.0})
    assert control.decidir()[1] is None                      # menos de 20 s desde la orden anterior
    control.t_cambio = time.monotonic() - 25
    assert control.decidir() == ("actuando", 80)             # ningún límite es seguro, se queda en el mínimo


def test_predictivo_sin_predicciones_vuelve_a_las_reglas(control):
    predictivo(control)
    datos(control, T=80, T30=90)                             # el modelo no publica los picos por límite
    assert control.decidir() == ("actuando", 99)
    assert control.bus.temas("gd/pc1/evento/control")[-1]["contexto"]["regla"] == "bajar"


def test_la_estrategia_se_cambia_por_configuracion(control):
    control.al_config("gd/pc1/config", {"control": {"estrategia": "predictivo"}})
    assert control.cfg["estrategia"] == "predictivo"
    control.al_config("gd/pc1/config", {"control": {"estrategia": "magia"}})
    assert control.cfg["estrategia"] == "predictivo"
