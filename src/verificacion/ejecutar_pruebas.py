"""Ejecuta las pruebas automáticas (tests, pytest) y guarda el informe en docs/verificacion.

Deja pruebas_automaticas_AAAAMMDD_HHMM.xml (formato JUnit, legible por cualquier herramienta de integración continua) y
pruebas_automaticas_AAAAMMDD_HHMM.json con el recuento por fichero, que lee el documento de verificación. Las pruebas no
usan el hardware, el bus ni Docker (tests/conftest.py bloquea la escritura del límite real).
Uso. .venv\\Scripts\\python.exe src\\verificacion\\ejecutar_pruebas.py
"""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DESCRIPCION = {
    "test_rc": "Modelo MOD-001, circuito, turbo, escalones, predictor y fantasma",
    "test_control": "Regla de control, umbrales, intervalo, mínimo, modos y vuelta a fábrica",
    "test_conector": "Lista blanca de escritura y calidad del dato V, Q y K",
    "test_vigilante": "Detección de fallos y restitución del 100 %",
    "test_tendencia": "Mantenimiento predictivo de la refrigeración (MOD-002)",
    "test_servidor": "API del cuadro de mando, roles, PIN y validación de entradas",
    "test_paquete": "Paquete de instalación sin secretos y con manifiesto correcto",
    "test_documentos": "Trazabilidad, matriz de verificación y normas de redacción",
    "test_seguridad": "Bloqueo de la escritura del límite real durante las pruebas",
    "test_avisos": "Avisos de Windows, qué avisa, una vez por episodio y sin saturar",
    "test_comparaciones": "Tiempo de cada tarea en el A/B con carga real",
    "test_recalibracion": "Recalibración automática, propone solo si mejora y nunca adopta sola",
}


def main():
    sello = datetime.now().strftime("%Y%m%d_%H%M")
    salida = RAIZ / "docs" / "verificacion"
    xml = salida / f"pruebas_automaticas_{sello}.xml"
    r = subprocess.run([sys.executable, "-m", "pytest", f"--junitxml={xml}", "-o", "junit_family=xunit2"], cwd=RAIZ)
    suite = ET.parse(xml).getroot()
    suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
    por = defaultdict(lambda: {"pruebas": 0, "fallos": 0, "omitidas": 0, "segundos": 0.0})
    fallidas = []
    for caso in suite.iter("testcase"):
        mod = caso.get("classname", "").split(".")[-1]
        x = por[mod]
        x["pruebas"] += 1
        x["segundos"] += float(caso.get("time", 0))
        if caso.find("failure") is not None or caso.find("error") is not None:
            x["fallos"] += 1
            fallidas.append(f"{mod}::{caso.get('name')}")
        elif caso.find("skipped") is not None:
            x["omitidas"] += 1
    res = {"fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "informe_junit": xml.name,
           "total": sum(x["pruebas"] for x in por.values()), "fallos": len(fallidas),
           "segundos": round(float(suite.get("time", 0)), 2), "fallidas": fallidas,
           "modulos": {m: {**x, "segundos": round(x["segundos"], 2), "descripcion": DESCRIPCION.get(m, "")} for m, x in sorted(por.items())},
           "veredicto": {"todas_pasan": not fallidas and r.returncode == 0}}
    (salida / f"pruebas_automaticas_{sello}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{res['total']} pruebas, {res['fallos']} fallos, {res['segundos']} s. Informe en docs/verificacion/pruebas_automaticas_{sello}.json")
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
