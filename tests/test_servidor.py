"""API del cuadro de mando (src/dashboard/servidor.py, UD-12). Roles y validación de entradas (REQ-0130).
Se usa un bus falso y un PIN de prueba, nunca el de config/.env."""
import time
import types

import pytest
from fastapi.testclient import TestClient

import gdbus
from conftest import FakeBus, cargar

PIN_PRUEBA = "4821"


@pytest.fixture(scope="module")
def srv():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(gdbus, "Servicio", FakeBus)
        mp.setattr(gdbus, "leer_env", lambda: {"IHM_PIN_ADMIN": PIN_PRUEBA})
        mod = cargar("src/dashboard/servidor.py", "servidor_ihm")
        # entrar() espera 0,5 s para frenar intentos. Solo en este módulo, sin tocar time.sleep del resto de pruebas
        mp.setattr(mod, "time", types.SimpleNamespace(**{k: getattr(time, k) for k in dir(time) if not k.startswith("_")}))
        mp.setattr(mod.time, "sleep", lambda s: None)
        yield mod


@pytest.fixture
def cli(srv, monkeypatch):
    monkeypatch.setattr(gdbus, "leer_env", lambda: {"IHM_PIN_ADMIN": PIN_PRUEBA})
    srv.bus.publicados.clear()
    srv.est.src = "real"
    return TestClient(srv.app)


def test_modelo(cli):
    r = cli.get("/api/modelo")
    assert r.status_code == 200 and r.json()["version"] == "v1.2" and r.json()["T_freno"] == 94.0


@pytest.mark.parametrize("modo, codigo", [("automatico", 200), ("recomendacion", 200), ("apagado", 200), ("turbo", 400), (None, 400)])
def test_modo(cli, srv, modo, codigo):
    assert cli.post("/api/modo", json={"modo": modo}).status_code == codigo
    if codigo == 200:
        tema, d = srv.bus.publicados[-1]
        assert tema == "gd/pc1/config" and d["control"]["modo"] == modo


def test_pin_incorrecto(cli):
    assert cli.post("/api/admin/entrar", json={"pin": "0000"}).status_code == 403


def test_ajustes_sin_rol_de_administrador(cli):
    assert cli.post("/api/admin/ajustes", json={"T_obj": 85, "minimo": 70}).status_code == 403
    assert cli.post("/api/admin/ajustes", json={"ficha": "inventada", "T_obj": 85, "minimo": 70}).status_code == 403


@pytest.mark.parametrize("T_obj, minimo, codigo", [(85, 70, 200), (96, 70, 400), (69, 70, 400), (85, 59, 400), (85, 70.5, 400)])
def test_ajustes_con_rol(cli, srv, T_obj, minimo, codigo):
    ficha = cli.post("/api/admin/entrar", json={"pin": PIN_PRUEBA}).json()["ficha"]
    r = cli.post("/api/admin/ajustes", json={"ficha": ficha, "T_obj": T_obj, "minimo": minimo})
    assert r.status_code == codigo
    if codigo == 200:
        assert srv.bus.publicados[-1][1]["control"] == {"T_obj": 85.0, "minimo": 70}


def test_cambiar_el_pin_cierra_las_sesiones(cli, monkeypatch):
    ficha = cli.post("/api/admin/entrar", json={"pin": PIN_PRUEBA}).json()["ficha"]
    monkeypatch.setattr(gdbus, "leer_env", lambda: {"IHM_PIN_ADMIN": "7319"})
    assert cli.post("/api/admin/entrar", json={"pin": PIN_PRUEBA}).status_code == 403
    assert cli.post("/api/admin/ajustes", json={"ficha": ficha, "T_obj": 85, "minimo": 70}).status_code == 403


def test_escenarios(cli, srv):
    assert cli.post("/api/escenario", json={"tipo": "cualquiera"}).status_code == 400
    r = cli.post("/api/escenario", json={"tipo": "limite", "valor": 80})
    assert r.status_code == 200
    tema, d = srv.bus.publicados[-1]
    assert tema == "gd/pc1/escenario/peticion" and d["id"] == r.json()["id"] and d["valor"] == 80


def test_controles_del_simulador_solo_con_el_activo_virtual(cli, srv):
    assert cli.post("/api/sim/config", json={"carga": 100}).status_code == 409
    assert cli.post("/api/sim/ventilador", json={"v": 50}).status_code == 409
    srv.est.src = "sim"
    assert cli.post("/api/sim/config", json={"carga": 100}).status_code == 200
    assert cli.post("/api/sim/ventilador", json={"v": 150}).status_code == 400
    assert cli.post("/api/sim/ventilador", json={"v": 50}).status_code == 200


def test_activar_y_desactivar_los_avisos(cli, srv, tmp_path, monkeypatch):
    monkeypatch.setattr(srv.avisador, "ajustes", tmp_path / "ajustes.json")
    assert cli.post("/api/avisos", json={"activos": "no"}).status_code == 400
    assert cli.post("/api/avisos", json={"activos": False}).json()["activos"] is False
    assert srv.est.instantanea()["avisos"] is False
    assert cli.post("/api/avisos", json={"activos": True}).json()["activos"] is True


def test_elegir_la_estrategia_con_rol(cli, srv):
    ficha = cli.post("/api/admin/entrar", json={"pin": PIN_PRUEBA}).json()["ficha"]
    assert cli.post("/api/admin/ajustes", json={"ficha": ficha, "T_obj": 90, "minimo": 60, "estrategia": "magia"}).status_code == 400
    assert cli.post("/api/admin/ajustes", json={"ficha": ficha, "T_obj": 90, "minimo": 60, "estrategia": "predictivo"}).status_code == 200
    assert srv.bus.publicados[-1][1]["control"]["estrategia"] == "predictivo"


def test_recalibracion_solo_con_rol_y_sin_candidata(cli, srv, tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "RAIZ", tmp_path)
    for ruta in ("buscar", "aprobar", "descartar"):
        assert cli.post(f"/api/admin/modelo/{ruta}", json={}).status_code == 403
    ficha = cli.post("/api/admin/entrar", json={"pin": PIN_PRUEBA}).json()["ficha"]
    assert cli.post("/api/admin/modelo/aprobar", json={"ficha": ficha}).status_code == 404
    assert cli.post("/api/admin/modelo/descartar", json={"ficha": ficha}).status_code == 404
    r = cli.get("/api/modelo/recalibracion").json()
    assert r["candidata"] is None and r["informe"] is None


def test_buscar_lanza_la_recalibracion_y_avisa_si_hay_candidata(cli, srv, monkeypatch):
    import threading
    hecho = threading.Event()

    class Falso:
        def proponer(self, dias):
            hecho.set()
            return {"estado": "candidata", "version_candidata": "v1.3", "mejora_reciente": 0.4}
    avisos = []
    monkeypatch.setattr(srv.recal, "modulo", lambda: Falso())
    monkeypatch.setattr(srv.avisador, "alerta", lambda d: avisos.append(d))
    ficha = cli.post("/api/admin/entrar", json={"pin": PIN_PRUEBA}).json()["ficha"]
    assert cli.post("/api/admin/modelo/buscar", json={"ficha": ficha}).status_code == 200
    assert hecho.wait(5)
    for _ in range(50):
        if avisos:
            break
        __import__("time").sleep(0.05)
    assert avisos and avisos[0]["codigo"] == "MOD-CANDIDATA"
