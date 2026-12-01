"""Herramienta de comprobación. Resume lo guardado en el historian InfluxDB en los últimos N minutos.

Uso. .venv\\Scripts\\python.exe src\\captura\\consultar_historian.py [minutos]
"""
import sys
from pathlib import Path

from influxdb_client import InfluxDBClient

RAIZ = Path(__file__).resolve().parents[2]
env = dict(l.split("=", 1) for l in (RAIZ / "config" / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
minutos = int(sys.argv[1]) if len(sys.argv) > 1 else 60
consulta = f'''
from(bucket: "{env["INFLUX_BUCKET"]}")
  |> range(start: -{minutos}m)
  |> filter(fn: (r) => r._measurement == "tag" and (r._field == "v" or r._field == "v_txt"))
  |> group(columns: ["t"])
'''
with InfluxDBClient(url=env["INFLUX_URL"], token=env["INFLUX_TOKEN"], org=env["INFLUX_ORG"]) as c:
    tablas = c.query_api().query(consulta)
    total = 0
    for tabla in tablas:
        regs = tabla.records
        total += len(regs)
        u = regs[-1]
        print(f"{u.values['t']:40s} puntos={len(regs):4d} último={u.get_value()} ({u.get_time():%H:%M:%S} UTC)")
    print(f"total de puntos en {minutos} min, {total}")
