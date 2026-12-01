"""Validación de la memoria de la demanda escalada con la carga (MOD-001 v1.2 con memo_carga, 26/11).

En el A/B abB2 el control volvió al 100 % con la carga aún alta y el turbo llevó el chip al freno, porque el predictor
olvidaba la demanda recordada cuando bajaba la potencia. Se reproduce cada prueba con los parámetros v1.2 con y sin
memo_carga y, en cada vuelta real al 100 %, se calcula si el control la habría permitido (prevista a 30 s y pico con
el 100 % en 83 °C o menos) y si en los 60 s siguientes el chip llegó a 94 °C.
- Las vueltas seguidas de freno deberían quedar bloqueadas.
- Las vueltas sin freno (la carga ya había bajado) deberían seguir permitidas, para no limitar de más.
Uso. .venv\\Scripts\\python.exe src\\modelo\\validar_memoria.py
Resultado en docs/ensayos/validacion_memoria.json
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

UMBRAL = 83.0


def vueltas(d, p, caducada=False, guarda=True):
    """caducada simula lo que pasó en vivo, tras cada orden llega la lectura anterior del límite y la buena no llega
    hasta 4 s después. Sin guarda se fuerza a aceptar esa lectura, como hacía el predictor antes del 26/11."""
    pr = rc.Predictor(p)
    L_ant, out = 100.0, []
    filas = d.reset_index(drop=True)
    vieja, hasta = None, -1
    for i, f in filas.iterrows():
        L = float(f["limite"])
        if L != L_ant:
            pr.orden(L)
            if caducada:
                vieja, hasta = L_ant, i + 5
        pr.actualizar(float(f["T"]), float(f["P"]), float(f["rpm"]), gpu=f["gpu"], carga=f["carga"])
        if caducada and vieja is not None and i <= hasta:
            if i == hasta - 4:                       # la lectura caducada llega un segundo después de la orden
                t = pr.t_orden
                if not guarda:
                    pr.t_orden = 1e9
                pr.realimentacion(vieja)
                pr.t_orden = t
        else:
            pr.realimentacion(L)
        sig = float(filas.loc[i + 1, "limite"]) if i + 1 < len(filas) else L
        if L < 100 and sig >= 100:                              # el control vuelve al 100 % en el segundo siguiente
            r, rs = pr.prever(), pr.prever(limite_hipotetico=100.0)
            pico = max(rs.T30, rs.Tmax30)
            freno = bool((filas.loc[i + 1:i + 61, "T"] >= 94).any())
            out.append({"s": float(f["s"]), "fase": str(f["fase"]), "carga": round(float(f["carga"]), 1), "T30": round(r.T30, 1),
                        "pico_100": round(pico, 1), "permitiria": bool(r.T30 <= UMBRAL and pico <= UMBRAL), "freno_despues": freno})
        L_ant = L
    return out


def main():
    from influxdb_client import InfluxDBClient
    env = gdbus.leer_env()
    base = rc.Parametros.cargar("v1.2")
    variantes = {"lectura caducada, sin guarda (como en vivo)": (base.copia(memo_carga=False), True, False),
                 "lectura caducada, con guarda": (base.copia(memo_carga=False), True, True),
                 "lectura caducada, con guarda y memo_carga": (base.copia(memo_carga=True), True, True)}
    res = {}
    with InfluxDBClient(url=env.get("INFLUX_URL", "http://127.0.0.1:8086"), token=env["INFLUX_TOKEN"], org=env["INFLUX_ORG"]) as c:
        for et in ("abB", "abB2", "bc4", "bc6"):
            fs = sorted((RAIZ / "data" / "ensayos").glob(f"bucle_{et}_*.csv"))
            if not fs:
                continue
            d = pd.read_csv(fs[-1]).dropna(subset=["T", "P", "rpm", "limite", "carga"])
            t = pd.to_datetime(d["ts_utc"], utc=True)
            g = gpu(c, env["INFLUX_BUCKET"], t.min().to_pydatetime() - timedelta(seconds=2), t.max().to_pydatetime() + timedelta(seconds=2))
            d["gpu"] = [g.get(int(x.timestamp()), 0.0) for x in t]
            res[et] = {}
            for nombre, (p, caducada, guarda) in variantes.items():
                v = vueltas(d, p, caducada, guarda)
                malas = [x for x in v if x["freno_despues"]]
                buenas = [x for x in v if not x["freno_despues"]]
                res[et][nombre] = {"vueltas_al_100": len(v), "con_freno_despues": len(malas),
                                   "con_freno_y_permitidas": sum(x["permitiria"] for x in malas),
                                   "sin_freno_y_permitidas": sum(x["permitiria"] for x in buenas), "detalle": v}
    out = RAIZ / "docs" / "ensayos" / "validacion_memoria.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for et, r in res.items():
        for n, x in r.items():
            print(f"{et:5s} {n:44s} vueltas {x['vueltas_al_100']:2d}, con freno {x['con_freno_despues']:2d} (permitidas {x['con_freno_y_permitidas']}), "
                  f"sin freno permitidas {x['sin_freno_y_permitidas']} de {x['vueltas_al_100'] - x['con_freno_despues']}")


if __name__ == "__main__":
    main()
