"""Paquete de instalación (src/infra/empaquetar.py, REQ-0121). Sin secretos ni datos y con un manifiesto que cuadra."""
import hashlib
import json
import zipfile

import pytest

import empaquetar


@pytest.fixture(scope="module")
def paquete(tmp_path_factory):
    ruta = empaquetar.main(tmp_path_factory.mktemp("paquete"))
    with zipfile.ZipFile(ruta) as z:
        yield z


def test_no_lleva_secretos_ni_datos(paquete):
    nombres = paquete.namelist()
    prohibidos = [n for n in nombres if n.endswith((".env", "/passwd", "/acl")) or n.startswith(("data/", ".venv/", "tools/", "config/.env"))
                  or "node_modules/" in n or "__pycache__/" in n or n.endswith(".pyc")]
    assert prohibidos == []


def test_lleva_lo_necesario_para_instalar(paquete):
    nombres = set(paquete.namelist())
    for n in ("docker-compose.yml", "requirements.txt", "config/mosquitto/mosquitto.conf", "src/infra/instalar.ps1",
              "src/dashboard/web/dist/index.html", "src/verificacion/prueba_instalacion.py", "docs/maqueta/maqueta_PC1.json",
              "INSTALAR.txt", "manifiesto.json"):
        assert n in nombres, n
    assert any(n.startswith("modelos/MOD-001/v1.2/") for n in nombres)


def test_el_manifiesto_cuadra_con_el_contenido(paquete):
    m = json.loads(paquete.read("manifiesto.json"))["ficheros"]
    assert set(m) == set(paquete.namelist()) - {"manifiesto.json", "INSTALAR.txt"}
    for nombre, x in m.items():
        datos = paquete.read(nombre)
        assert len(datos) == x["bytes"] and hashlib.sha256(datos).hexdigest() == x["sha256"], nombre
