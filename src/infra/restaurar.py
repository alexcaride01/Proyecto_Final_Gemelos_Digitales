"""Restauración de una copia de seguridad del gemelo (procedimiento de operación, paso 8 de la guía).

  --prueba      (por defecto) comprueba la copia sin tocar nada del sistema en marcha. Verifica las sumas SHA-256 del
                manifiesto, abre las bases SQLite y restaura la copia de InfluxDB en un contenedor temporal aparte
                (influxdb:2.7.11 sin puertos publicados) para contar los puntos del bucket. Al terminar lo elimina.
  --confirmar   restauración real. Para el control (deja el límite al 100 %), restaura InfluxDB con influx restore
                --full, copia las SQLite, los modelos, la maqueta y, con --con-config, la configuración y las
                credenciales, y vuelve a arrancar los servicios. Sustituye los datos actuales.
Uso. .venv\\Scripts\\python.exe src\\infra\\restaurar.py data\\copias\\AAAAMMDD_HHMM [--prueba | --confirmar [--con-config]]
"""
import argparse
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402

CONTENEDOR = "gemelo-termico-influxdb-1"
TEMPORAL = "gd-prueba-restauracion"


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


def contar(contenedor, env, token):
    flux = f'from(bucket: "{env["INFLUX_BUCKET"]}") |> range(start: 0) |> filter(fn: (r) => r._field == "v") |> group() |> count()'
    r = docker("exec", contenedor, "influx", "query", flux, "-t", token, "-o", env["INFLUX_ORG"], "--raw")
    filas = [l for l in r.stdout.splitlines() if l and not l.startswith("#") and "_value" not in l]
    return int(filas[-1].split(",")[-1]) if filas else 0


def comprobar_ficheros(copia):
    m = json.loads((copia / "manifiesto.json").read_text(encoding="utf-8"))
    malos = [k for k, v in m["ficheros"].items() if not (copia / k).exists() or sha256(copia / k) != v["sha256"]]
    return m, malos


def prueba(copia, env):
    res = {}
    m, malos = comprobar_ficheros(copia)
    res["ficheros"] = len(m["ficheros"])
    res["sumas_incorrectas"] = malos
    res["sqlite"] = {}
    for db in sorted((copia / "sqlite").glob("*.sqlite")):
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        tablas = [t for (t,) in con.execute("select name from sqlite_master where type = 'table'")]
        res["sqlite"][db.name] = {t: con.execute(f"select count(*) from {t}").fetchone()[0] for t in tablas}
        con.close()
    # InfluxDB en un contenedor temporal aislado
    docker("rm", "-f", TEMPORAL, comprobar=False)
    token_tmp = "prueba-restauracion-" + str(int(time.time()))
    docker("run", "-d", "--name", TEMPORAL, "-e", "DOCKER_INFLUXDB_INIT_MODE=setup", "-e", "DOCKER_INFLUXDB_INIT_USERNAME=prueba",
           "-e", "DOCKER_INFLUXDB_INIT_PASSWORD=prueba-restauracion", "-e", "DOCKER_INFLUXDB_INIT_ORG=prueba",
           "-e", "DOCKER_INFLUXDB_INIT_BUCKET=prueba", "-e", f"DOCKER_INFLUXDB_INIT_ADMIN_TOKEN={token_tmp}", "influxdb:2.7.11")
    try:
        for _ in range(60):
            if docker("exec", TEMPORAL, "influx", "ping", comprobar=False).returncode == 0:
                break
            time.sleep(1)
        time.sleep(3)
        docker("cp", str(copia / "influx"), f"{TEMPORAL}:/tmp/restaurar")
        t0 = time.time()
        docker("exec", TEMPORAL, "influx", "restore", "/tmp/restaurar", "--full", "-t", token_tmp)
        res["influx_restauracion_s"] = round(time.time() - t0, 1)
        res["puntos_restaurados"] = contar(TEMPORAL, env, env["INFLUX_TOKEN"])
    finally:
        docker("rm", "-f", TEMPORAL, comprobar=False)
    res["puntos_en_produccion_ahora"] = contar(CONTENEDOR, env, env["INFLUX_TOKEN"])
    res["correcta"] = not malos and res["puntos_restaurados"] > 0
    return res


def real(copia, env, con_config):
    m, malos = comprobar_ficheros(copia)
    if malos:
        sys.exit(f"la copia está dañada, {len(malos)} ficheros no coinciden con el manifiesto")
    compose = ["compose", "--env-file", "config/.env"]
    subprocess.run(["docker", *compose, "stop", "control"], cwd=RAIZ)          # deja el límite al 100 %
    docker("cp", str(copia / "influx"), f"{CONTENEDOR}:/tmp/restaurar")
    docker("exec", CONTENEDOR, "influx", "restore", "/tmp/restaurar", "--full", "-t", env["INFLUX_TOKEN"])
    for db in (copia / "sqlite").glob("*.sqlite"):
        destino = RAIZ / "data" / ("control" if db.name == "eventos.sqlite" else "alertas") / db.name
        shutil.copy2(db, destino)
    shutil.copytree(copia / "modelos", RAIZ / "modelos", dirs_exist_ok=True)
    shutil.copytree(copia / "maqueta", RAIZ / "docs" / "maqueta", dirs_exist_ok=True)
    if con_config and (copia / "config").exists():
        shutil.copytree(copia / "config", RAIZ / "config", dirs_exist_ok=True)
    subprocess.run(["docker", *compose, "up", "-d"], cwd=RAIZ)
    return {"restaurada": str(copia), "con_config": con_config}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("copia")
    ap.add_argument("--confirmar", action="store_true")
    ap.add_argument("--con-config", action="store_true")
    a = ap.parse_args()
    copia = Path(a.copia).resolve()
    env = gdbus.leer_env()
    res = real(copia, env, a.con_config) if a.confirmar else prueba(copia, env)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if not a.confirmar:
        out = RAIZ / "docs" / "verificacion" / f"prueba_restauracion_{copia.name}.json"
        out.write_text(json.dumps(dict(copia=str(copia.relative_to(RAIZ)), **res), ensure_ascii=False, indent=1), encoding="utf-8")
        print("guardado en", out)


if __name__ == "__main__":
    main()
