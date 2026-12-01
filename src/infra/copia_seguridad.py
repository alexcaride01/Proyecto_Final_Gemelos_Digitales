"""Copia de seguridad del gemelo digital térmico (procedimiento de operación, paso 8 de la guía).

Crea data/copias/AAAAMMDD_HHMM con
  influx/        copia completa de InfluxDB (influx backup dentro del contenedor, con el token de config/.env)
  sqlite/        registro de cambios del control y alertas, copiados con la API de copia de SQLite (coherentes en caliente)
  modelos/       parámetros, calibración y validación de MOD-001 de todas las versiones
  maqueta/       maqueta digital (JSON y glTF)
  config/        config/.env, usuarios, ACL y configuración de Mosquitto (salvo con --sin-credenciales)
  lago/          solo con --con-lago, el lago de datos JSONL completo (puede ocupar varios GB)
  manifiesto.json con el tamaño y la suma SHA-256 de cada fichero, para comprobar la copia al restaurar.
La copia contiene credenciales salvo con --sin-credenciales, de modo que debe guardarse en un lugar protegido.
Uso. .venv\\Scripts\\python.exe src\\infra\\copia_seguridad.py [--con-lago] [--sin-credenciales]
"""
import argparse
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402

CONTENEDOR = "gemelo-termico-influxdb-1"
SQLITE = [RAIZ / "data" / "control" / "eventos.sqlite", RAIZ / "data" / "alertas" / "alertas.sqlite"]


def sha256(f):
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for bloque in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def docker(*args, comprobar=True):
    r = subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if comprobar and r.returncode != 0:
        raise RuntimeError(f"docker {args[0]} falló, {r.stderr.strip()[:300]}")
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--con-lago", action="store_true")
    ap.add_argument("--sin-credenciales", action="store_true")
    a = ap.parse_args()
    env = gdbus.leer_env()
    destino = RAIZ / "data" / "copias" / datetime.now().strftime("%Y%m%d_%H%M")
    destino.mkdir(parents=True, exist_ok=True)
    print("copia en", destino.relative_to(RAIZ))
    # InfluxDB
    docker("exec", CONTENEDOR, "rm", "-rf", "/tmp/copia_gd", comprobar=False)
    docker("exec", CONTENEDOR, "influx", "backup", "/tmp/copia_gd", "-t", env["INFLUX_TOKEN"])
    docker("cp", f"{CONTENEDOR}:/tmp/copia_gd", str(destino / "influx"))
    docker("exec", CONTENEDOR, "rm", "-rf", "/tmp/copia_gd", comprobar=False)
    print("  influx ok")
    # SQLite en caliente
    (destino / "sqlite").mkdir()
    for db in SQLITE:
        if db.exists():
            with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as origen, sqlite3.connect(destino / "sqlite" / db.name) as copia:
                origen.backup(copia)
    print("  sqlite ok")
    shutil.copytree(RAIZ / "modelos", destino / "modelos")
    shutil.copytree(RAIZ / "docs" / "maqueta", destino / "maqueta")
    if not a.sin_credenciales:
        (destino / "config").mkdir()
        shutil.copy2(RAIZ / "config" / ".env", destino / "config" / ".env")
        shutil.copytree(RAIZ / "config" / "mosquitto", destino / "config" / "mosquitto")
    if a.con_lago:
        shutil.copytree(RAIZ / "data" / "lago", destino / "lago")
    ficheros = {str(f.relative_to(destino)).replace("\\", "/"): {"bytes": f.stat().st_size, "sha256": sha256(f)}
                for f in sorted(destino.rglob("*")) if f.is_file()}
    manifiesto = dict(fecha=datetime.now().isoformat(timespec="seconds"), con_lago=a.con_lago, con_credenciales=not a.sin_credenciales,
                      influx_imagen="influxdb:2.7.11", ficheros=ficheros, total_bytes=sum(x["bytes"] for x in ficheros.values()))
    (destino / "manifiesto.json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  {len(ficheros)} ficheros, {manifiesto['total_bytes'] / 1e6:.1f} MB, manifiesto.json escrito")


if __name__ == "__main__":
    main()
