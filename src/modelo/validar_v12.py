"""Validación de MOD-001 v1.2 frente a v1.1 en las pruebas de bucle cerrado bc4, bc5 y bc6 (26/11).

Reproduce cada prueba segundo a segundo como lo hace el servicio del modelo (orden al cambiar el límite, carga de la
gráfica integrada de InfluxDB) y, en cada segundo con el límite puesto, calcula si el control podría subirlo, es decir
si la prevista a 30 s y el pico previsto con el límite de vuelta al 100 % (el único paso que devuelve el turbo) quedan en 83 °C o menos (REQ-0031).
- Durante la carga no debería permitirlo, porque el turbo volvería (en bc5 lo permitió v1.1 y el chip tocó 94 °C).
- Al acabar la carga sí, para no quedarse limitando de más.
Uso. .venv\\Scripts\\python.exe src\\modelo\\validar_v12.py
Resultado en docs/ensayos/validacion_v12_bucle.json
"""
import json
import sys
from datetime import timedelta
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
sys.path.insert(0, str(RAIZ / "src" / "modelo"))
import gdbus  # noqa: E402
import rc  # noqa: E402
from calibrar_gpu import gpu  # noqa: E402

UMBRAL_SUBIR = 83.0


def recorrer(d, p):
    pr = rc.Predictor(p)
    L_ant, filas = 100.0, []
    for _, f in d.iterrows():
        L = float(f["limite"])
        if L != L_ant:
            pr.orden(L)
            L_ant = L
        pr.actualizar(float(f["T"]), float(f["P"]), float(f["rpm"]), gpu=f["gpu"])
        pr.realimentacion(L)
        r = pr.prever()
        if L < 100:
            # el paso peligroso es la vuelta al 100 %, la única que devuelve el turbo (bajo el 100 % no hay turbo)
            rs = pr.prever(limite_hipotetico=100.0)
            subir = max(rs.T30, rs.Tmax30)
            filas.append((f["fase"], f["s"], r.T30, subir, r.T30 <= UMBRAL_SUBIR and subir <= UMBRAL_SUBIR))
    return pd.DataFrame(filas, columns=["fase", "s", "T30", "subir", "permite"])


def main():
    from influxdb_client import InfluxDBClient
    env = gdbus.leer_env()
    versiones = {v: rc.Parametros.cargar(v) for v in ("v1.1", "v1.2")}
    res = {}
    with InfluxDBClient(url=env.get("INFLUX_URL", "http://127.0.0.1:8086"), token=env["INFLUX_TOKEN"], org=env["INFLUX_ORG"]) as c:
        for et in ("bc4", "bc5", "bc6"):
            d = pd.read_csv(next((RAIZ / "data" / "ensayos").glob(f"bucle_{et}_*.csv")))
            d = d.dropna(subset=["T", "P", "rpm", "limite"])
            t = pd.to_datetime(d["ts_utc"], utc=True)
            g = gpu(c, env["INFLUX_BUCKET"], t.min().to_pydatetime() - timedelta(seconds=2), t.max().to_pydatetime() + timedelta(seconds=2))
            d["gpu"] = [g.get(int(x.timestamp()), 0.0) for x in t]
            res[et] = {"gpu_media_en_carga": round(d[d["fase"].astype(str).str.startswith("carga")]["gpu"].mean(), 1)}
            for v, p in versiones.items():
                r = recorrer(d, p)
                carga = r[r["fase"].astype(str).str.startswith("carga")]
                fin = r[~r["fase"].astype(str).str.startswith("carga")]
                res[et][v] = {"s_con_limite_en_carga": len(carga),
                              "s_en_carga_que_permitirian_subir": int(carga["permite"].sum()),
                              "pico_subir_minimo_en_carga": round(float(carga["subir"].min()), 1) if len(carga) else None,
                              "permite_subir_al_acabar": bool(fin["permite"].any()) if len(fin) else None}
    out = RAIZ / "docs" / "ensayos" / "validacion_v12_bucle.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
