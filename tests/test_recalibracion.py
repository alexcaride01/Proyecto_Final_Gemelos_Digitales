"""Recalibración automática de MOD-001 (src/modelo/recalibrar.py). Propone solo si mejora y nunca adopta sola.

Los datos son sintéticos, generados con el propio circuito con la refrigeración degradada (Rha un 25 % más alta y el
ambiente 3 °C más caliente), como si el disipador tuviera polvo en un día caluroso. Todo se escribe en carpetas
temporales, nunca en modelos/MOD-001.
"""
import json

import numpy as np
import pandas as pd
import pytest

import rc
from conftest import cargar

rec = cargar("src/modelo/recalibrar.py", "recalibrar")


def tramos_sinteticos(p, n=6, dur=700, semilla=1):
    """Tramos de uso con escalones de potencia, temperatura redondeada como el sensor."""
    rng = np.random.default_rng(semilla)
    c = rc.Circuito(p)
    trozos = []
    for _ in range(n):
        P = np.repeat(rng.choice([8.0, 18.0, 25.0, 32.0], size=dur // 70 + 1), 70)[:dur]
        rpm = np.full(dur, 2600.0)
        x = c.equilibrio_desde_chip(55.0, P[0])
        T = []
        for k in range(dur):
            x = c.paso(x, P[k], rpm[k], p.Ta)
            T.append(round(float(x[0])))
        trozos.append(pd.DataFrame({"t": np.arange(dur, dtype=float), "T": T, "P": P, "rpm": rpm, "carga": P * 2.5, "fase": ""}))
        trozos.append(pd.DataFrame({"t": np.arange(30, dtype=float), "T": np.nan, "P": np.nan, "rpm": np.nan, "carga": 0.0, "fase": ""}))
    return pd.concat(trozos, ignore_index=True)


@pytest.fixture
def carpetas(tmp_path, monkeypatch):
    dm = tmp_path / "MOD-001"
    (dm / "v1.2").mkdir(parents=True)
    (dm / "v1.2" / "params.json").write_text("{}", encoding="utf-8")
    (dm / "v1.2" / "calibracion.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(rec, "DIR_MODELO", dm)
    monkeypatch.setattr(rec, "CANDIDATAS", dm / "candidatas")
    monkeypatch.setattr(rec, "MIN_TRANSITORIOS", 10)
    return dm


def test_el_ajuste_se_acerca_a_la_refrigeracion_real():
    p = rc.Parametros.cargar()
    real = p.copia(Rha=p.Rha * 1.25, Ta=p.Ta + 3)
    tramos = rec.tramos_con_carga(tramos_sinteticos(real, n=3))
    q, info = rec.ajustar(p, tramos)
    assert info["rmse_libre_despues"] < 0.6 * info["rmse_libre_antes"]
    assert abs(q.Ta - real.Ta) < abs(p.Ta - real.Ta)


def test_propone_una_candidata_cuando_la_refrigeracion_ha_cambiado(carpetas):
    p = rc.Parametros.cargar()
    real = p.copia(Rha=p.Rha * 1.25, Ta=p.Ta + 3)
    inf = rec.proponer(df=tramos_sinteticos(real), referencia=[])
    assert inf["estado"] == "candidata", inf.get("motivo")
    assert inf["version_candidata"] == "v1.3" and inf["mejora_reciente"] >= rec.MEJORA_MIN
    carpeta = rec.candidata_pendiente()
    assert carpeta is not None and json.loads((carpeta / "params.json").read_text(encoding="utf-8"))["version"] == "v1.3"
    assert not (carpetas / "v1.3").exists()            # nunca se adopta sola


def test_no_propone_si_el_modelo_ya_es_bueno(carpetas):
    p = rc.Parametros.cargar()
    inf = rec.proponer(df=tramos_sinteticos(p), referencia=[])
    assert inf["estado"] == "sin_mejora" and rec.candidata_pendiente() is None


def test_sin_datos_suficientes(carpetas):
    p = rc.Parametros.cargar()
    inf = rec.proponer(df=tramos_sinteticos(p, n=2), referencia=[])
    assert inf["estado"] == "sin_datos_suficientes"


def test_aprobar_y_descartar(carpetas):
    p = rc.Parametros.cargar()
    real = p.copia(Rha=p.Rha * 1.25, Ta=p.Ta + 3)
    rec.proponer(df=tramos_sinteticos(real), referencia=[])
    destino = rec.aprobar(rec.candidata_pendiente())
    assert destino == carpetas / "v1.3"
    assert {f.name for f in destino.iterdir()} == {"params.json", "recalibracion.json", "calibracion.json"}
    assert rec.candidata_pendiente() is None
    rec.proponer(df=tramos_sinteticos(real, semilla=2), referencia=[])     # la siguiente sería la v1.4
    c = rec.candidata_pendiente()
    assert c.name.startswith("v1.4")
    rec.descartar(c)
    assert rec.candidata_pendiente() is None and not (carpetas / "v1.4").exists()
