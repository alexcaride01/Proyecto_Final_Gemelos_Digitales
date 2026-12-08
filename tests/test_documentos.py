"""Coherencia de la documentación (pasos 2 y 9 de la guía y normas de redacción del proyecto).

Trazabilidad capacidad, requisito y prueba, matriz de verificación sin avisos, estado de cada requisito según la matriz y
normas de los documentos generados (sin dos puntos ni flechas, cada figura y tabla con su fuente). Se salta en una
instalación hecha desde el paquete, que no lleva docs/fuentes ni los documentos.
"""
import json
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
FUENTES = RAIZ / "docs" / "fuentes"
if not FUENTES.exists():
    pytest.skip("sin docs/fuentes (instalación desde el paquete)", allow_module_level=True)
sys.path.insert(0, str(FUENTES))

import generar_requisitos as GR  # noqa: E402
import generar_verificacion as GV  # noqa: E402

DOCS = sorted((RAIZ / "docs").glob("*_Caride_Alex.docx"))
DOS_PUNTOS = re.compile(r"(?<![0-9]):(?![0-9/\\])")


def test_cada_capacidad_del_conops_tiene_requisito():
    activos = [r for r in GR.REQS]
    sin = [c for c, _, _ in GR.CAPACIDADES if not any(c in r["origen"] for r in activos)]
    assert sin == []


def test_cada_requisito_tiene_componente_metodo_y_lugar():
    for r in GR.REQS:
        assert r["componente"] and r["verificacion"] in "DTAI" and r["lugar"] in ("Des", "Lab", "Ope"), r["id"]
        assert r["prioridad"] in ("Imprescindible", "Deseable"), r["id"]


def test_numero_de_requisitos_en_el_rango_de_la_guia():
    assert 20 <= len(GR.REQS) <= 40


def test_matriz_sin_avisos_y_todos_verificados():
    res, avisos = GV.resolver()
    assert avisos == []
    assert {r["id"] for r in GR.REQS} == set(res)
    no = {k: v["resultado"] for k, v in res.items() if v["resultado"] != "Cumple"}
    assert no == {}


def test_estado_del_requisito_coincide_con_la_matriz():
    res, _ = GV.resolver()
    for r in GR.REQS:
        esperado = "Verificado" if res[r["id"]]["resultado"] == "Cumple" else r["estado"]
        assert r["estado"] == esperado, r["id"]


def test_cada_evidencia_existe():
    m = json.loads((RAIZ / "docs" / "verificacion" / "matriz.json").read_text(encoding="utf-8"))["requisitos"]
    faltan = [(k, e["fichero"]) for k, v in m.items() for e in v.get("evidencias", []) if not (RAIZ / e["fichero"]).exists()]
    assert faltan == []


@pytest.mark.parametrize("ruta", DOCS, ids=[d.stem for d in DOCS])
def test_documento_sin_dos_puntos_ni_flechas(ruta):
    import docx
    d = docx.Document(ruta)
    textos = [p.text for p in d.paragraphs] + [c.text for t in d.tables for f in t.rows for c in f.cells]
    malos = [t[:80] for t in textos if DOS_PUNTOS.search(t) or "->" in t or "→" in t]
    assert malos == []


@pytest.mark.parametrize("ruta", DOCS, ids=[d.stem for d in DOCS])
def test_cada_figura_y_tabla_lleva_fuente(ruta):
    import docx
    leyendas = [p.text for p in docx.Document(ruta).paragraphs if re.match(r"^(Figura|Tabla) [A-Z]?\.?\d", p.text.strip())]
    assert leyendas, "el documento no tiene leyendas"
    assert [x[:60] for x in leyendas if "Fuente" not in x] == []


MESES = {"noviembre": 11, "diciembre": 12}


@pytest.mark.parametrize("ruta", DOCS, ids=[d.stem for d in DOCS])
def test_portada_y_control_de_versiones_coinciden(ruta):
    """La portada lleva la última fila del control de versiones, con su fecha, y las versiones van en orden.

    Encontró el 08/12/2026 filas de versión anidadas en la anterior por un corchete sin cerrar (no salían en el
    documento ni en HISTORIAL.md) y portadas con una versión o una fecha antiguas.
    """
    import docx
    d = docx.Document(ruta)
    tablas = [t for t in d.tables if t.rows[0].cells[0].text == "Versión"]
    if not tablas:
        pytest.skip("documento sin tabla de control de versiones")
    filas = [(r.cells[0].text.strip(), r.cells[1].text.strip()) for r in tablas[0].rows[1:]]
    numeros = [tuple(int(x) for x in v.split(".")) for v, _ in filas]
    assert numeros == sorted(numeros) and len(set(numeros)) == len(numeros), filas
    ultima, fecha = filas[-1]
    portada = [c.text for t in d.tables[:3] for r in t.rows for c in r.cells] + [p.text for p in d.paragraphs[:25]]
    m = next((re.search(r"(\d+\.\d+), (\d+) de (\w+) de (\d{4})", x) for x in portada if re.search(r"\d+\.\d+, \d+ de \w+ de \d{4}", x)), None)
    assert m, "la portada no muestra la versión"
    assert m.group(1) == ultima
    assert f"{int(m.group(2)):02d}/{MESES[m.group(3)]:02d}/{m.group(4)}" == fecha
