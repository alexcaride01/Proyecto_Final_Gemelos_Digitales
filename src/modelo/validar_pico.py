"""Regla de actuación con el pico previsto en 30 s frente a la temperatura a 30 s (26/11).

En abB3 el chip llegó a 94 °C con el límite al 100 % porque la temperatura a 30 s (T30) se quedaba en unos 77 °C,
el modelo esperaba que el turbo acabara antes, mientras el pico dentro de esos 30 s (Tmax30) ya pasaba de 88 °C.
Se reproduce la mitad de fábrica del A/B (abA2, sin actuar) con MOD-001 v1.2 y se compara, para cada regla, cuántos
episodios de 94 °C anticipa (la regla se dispara entre 3 y 40 s antes), con cuánta antelación y cuántas falsas alarmas
da (disparos sin 90 °C o más en los 40 s siguientes).
Uso. .venv\\Scripts\\python.exe src\\modelo\\validar_pico.py
Resultado en docs/ensayos/validacion_pico.json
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

UMBRAL = 88.0


def episodios(T, umbral=94.0):
    """Inicio de cada episodio (primer segundo a umbral o más tras al menos 20 s por debajo)."""
    out, ultimo = [], -1e9
    for i, x in enumerate(T):
        if x >= umbral:
            if i - ultimo > 20:
                out.append(i)
            ultimo = i
    return out


def evaluar(disparo, T, ep):
    anticipados, antel = 0, []
    for e in ep:
        prev = [i for i in range(max(0, e - 40), e - 2) if disparo[i]]
        if prev:
            anticipados += 1
            antel.append(e - prev[0])
    falsas = 0
    i = 0
    while i < len(disparo):
        if disparo[i] and (i == 0 or not disparo[i - 1]):           # flanco de subida
            if not any(t >= 90 for t in T[i:i + 40]):
                falsas += 1
        i += 1
    return {"anticipados": anticipados, "de": len(ep), "antelacion_media_s": round(sum(antel) / len(antel), 1) if antel else None,
            "falsas_alarmas": falsas, "s_disparada": int(sum(disparo))}


def main():
    from influxdb_client import InfluxDBClient
    env = gdbus.leer_env()
    p = rc.Parametros.cargar("v1.2")
    d = pd.read_csv(next((RAIZ / "data" / "ensayos").glob("bucle_abA2_*.csv"))).dropna(subset=["T", "P", "rpm", "carga"])
    t = pd.to_datetime(d["ts_utc"], utc=True)
    with InfluxDBClient(url=env.get("INFLUX_URL", "http://127.0.0.1:8086"), token=env["INFLUX_TOKEN"], org=env["INFLUX_ORG"]) as c:
        g = gpu(c, env["INFLUX_BUCKET"], t.min().to_pydatetime() - timedelta(seconds=2), t.max().to_pydatetime() + timedelta(seconds=2))
    pr = rc.Predictor(p)
    T, t30, pico = [], [], []
    for (_, f), ts in zip(d.iterrows(), t):
        pr.actualizar(float(f["T"]), float(f["P"]), float(f["rpm"]), gpu=g.get(int(ts.timestamp()), 0.0), carga=float(f["carga"]))
        r = pr.prever()
        T.append(float(f["T"]))
        t30.append(r.T30)
        pico.append(max(r.T30, r.Tmax30))
    ep = episodios(T)
    res = {"ensayo": "abA2, perfil de fábrica del 26/11 (sin actuar)", "episodios_94": len(ep),
           "regla_T30": evaluar([x >= UMBRAL for x in t30], T, ep),
           "regla_pico_30": evaluar([x >= UMBRAL for x in pico], T, ep)}
    out = RAIZ / "docs" / "ensayos" / "validacion_pico.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
