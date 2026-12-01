"""Validación del fantasma (rc.Fantasma) con el experimento A/B del 24/11.

El fantasma estima la temperatura que habría tenido el chip sin el gemelo. Se pasa por la sesión con gemelo (abB, mismo
perfil de carga y misma semilla que abA) y se compara con lo que ocurrió de verdad sin gemelo (abA). Como la carga es la
misma, el fantasma de abB debería parecerse a la medida de abA en tiempo a 94 °C o más, máximo y tiempo a 90 °C o más.
También se pasa por abA, donde el límite nunca baja, para comprobar que el fantasma coincide con la medida.
Uso. .venv\\Scripts\\python.exe src\\modelo\\validar_fantasma.py
Resultado en docs/ensayos/validacion_fantasma.json
"""
import json
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "modelo"))
import rc  # noqa: E402


def recorrer(df, p):
    pr, fa = rc.Predictor(p), rc.Fantasma(p)
    L_ant = 100.0
    T, G, LIM = [], [], []
    for _, f in df.iterrows():
        if any(np.isnan(f[c]) for c in ("T", "P", "rpm")):
            continue
        L = float(f["limite"]) if "limite" in f and not np.isnan(f["limite"]) else 100.0
        if L != L_ant:
            pr.orden(L)        # en el servicio la orden llega por el bus antes que la realimentación
            L_ant = L
        pr.actualizar(float(f["T"]), float(f["P"]), float(f["rpm"]))
        pr.realimentacion(L)
        g = fa.actualizar(pr, float(f["T"]), float(f["P"]))
        T.append(float(f["T"]))
        G.append(np.nan if g is None else g)
        LIM.append(L)
    return np.array(T), np.array(G), np.array(LIM)


def resumen(x):
    x = x[~np.isnan(x)]
    return {"s_94": int((x >= 94).sum()), "s_90": int((x >= 90).sum()), "Tmax": round(float(x.max()), 2),
            "media": round(float(x.mean()), 2)}


def main():
    p = rc.Parametros.cargar()
    ens = RAIZ / "data" / "ensayos"
    import pandas as pd          # los CSV del A/B ya traen las columnas con su nombre corto (T, P, rpm, limite)
    a = pd.read_csv(next(ens.glob("bucle_abA_*.csv")))
    b = pd.read_csv(next(ens.glob("bucle_abB_*.csv")))
    Ta_, Ga, _ = recorrer(a, p)
    Tb, Gb, Lb = recorrer(b, p)
    res = {
        "modelo": p.version,
        "abA_medida_sin_gemelo": resumen(Ta_),
        "abA_fantasma": resumen(Ga),
        "abA_fantasma_frente_a_medida_mae": round(float(np.nanmean(np.abs(Ga - Ta_))), 2),
        "abB_medida_con_gemelo": resumen(Tb),
        "abB_fantasma_sin_gemelo": resumen(Gb),
        "abB_s_con_limite": int((Lb < 100).sum()),
        "nota": "El fantasma de abB se compara con la medida de abA (misma carga, sin gemelo). abA y abB no están "
                "alineados segundo a segundo, por eso se comparan los resúmenes y no las series.",
    }
    out = RAIZ / "docs" / "ensayos" / "validacion_fantasma.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
