"""Las pruebas no pueden tocar el procesador real (tests/conftest.py, bloquear_hardware)."""
import pytest

import potencia
from conftest import cargar


def test_escribir_el_limite_falla_en_las_pruebas():
    with pytest.raises(AssertionError):
        potencia.escribir_limite(60)


def test_la_api_de_energia_esta_bloqueada():
    with pytest.raises(AssertionError):
        potencia._pp.PowerWriteACValueIndex


def test_restituir_del_vigilante_tambien_esta_bloqueado():
    vig = cargar("src/control/vigilante.py", "vigilante")
    with pytest.raises(AssertionError):
        vig.restituir()
