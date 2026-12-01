"""Calibración de la potencia de la gráfica integrada (MOD-001 v1.2, 26/11).

La gráfica integrada va en el mismo encapsulado que la CPU y su potencia no baja al limitar la CPU. Se compara bc5
(cuadro de mando 3D abierto) con bc6 (cerrado), misma carga de CPU y mismo límite del 90 % (misma frecuencia), en los
segundos con el límite al 90 %. La diferencia de potencia del paquete dividida por la diferencia de carga de la
gráfica (PC1.GPU.load, de InfluxDB) da los W por cada punto de carga de la gráfica.
Uso. .venv\\Scripts\\python.exe src\\modelo\\calibrar_gpu.py
Resultado en docs/ensayos/calibracion_gpu.json
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402


def gpu(cliente, bucket, t0, t1):
    q = f'''from(bucket: "{bucket}") |> range(start: {t0.isoformat()}, stop: {t1.isoformat()})
      |> filter(fn: (r) => r._measurement == "tag" and r._field == "v" and r.t == "PC1.GPU.load")
      |> keep(columns: ["_time", "_value"])'''
    return {int(r.get_time().timestamp()): r.get_value() for t in cliente.query_api().query(q) for r in t.records}


def tramo(cliente, bucket, etiqueta):
    d = pd.read_csv(next((RAIZ / "data" / "ensayos").glob(f"bucle_{etiqueta}_*.csv")))
    d["t"] = pd.to_datetime(d["ts_utc"], utc=True)
    lim = d[(d["limite"] == 90) & d["fase"].astype(str).str.startswith("carga")].copy()
    lim = lim.iloc[5:]                                     # tras el cambio de límite
    g = gpu(cliente, bucket, lim["t"].min().to_pydatetime() - timedelta(seconds=2), lim["t"].max().to_pydatetime() + timedelta(seconds=2))
    lim["gpu"] = [g.get(int(t.timestamp())) for t in lim["t"]]
    lim = lim.dropna(subset=["gpu"])
    return {"segundos": len(lim), "P_media": round(lim["P"].mean(), 2), "gpu_media": round(lim["gpu"].mean(), 1),
            "f_media": round(lim["f"].mean()), "T_media": round(lim["T"].mean(), 1)}


def main():
    from influxdb_client import InfluxDBClient
    env = gdbus.leer_env()
    with InfluxDBClient(url=env.get("INFLUX_URL", "http://127.0.0.1:8086"), token=env["INFLUX_TOKEN"], org=env["INFLUX_ORG"]) as c:
        b5, b6 = tramo(c, env["INFLUX_BUCKET"], "bc5"), tramo(c, env["INFLUX_BUCKET"], "bc6")
    k = (b5["P_media"] - b6["P_media"]) / (b5["gpu_media"] - b6["gpu_media"])
    res = {"bc5_cuadro_de_mando_abierto": b5, "bc6_cerrado": b6, "k_gpu_W_por_punto": round(k, 4),
           "nota": "Misma carga y misma frecuencia (límite al 90 %), la diferencia de potencia se atribuye a la gráfica integrada"}
    out = RAIZ / "docs" / "ensayos" / "calibracion_gpu.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
