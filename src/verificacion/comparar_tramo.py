"""Compara varios ensayos de bucle cerrado con el mismo perfil hasta el inicio de una fase (02/12/2026).

Sirve cuando un ensayo se cortó antes de acabar. Se compara cada ensayo solo hasta el inicio de la misma fase, con el
trabajo acumulado del fichero de fases y la temperatura del fichero de bucle, y la pérdida se calcula frente al primero.
Busca también picos de un solo segundo (sube y baja más de 12 °C), que no son un freno sostenido.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\comparar_tramo.py --fase v37_100 --nombre comparacion_predictivo abA2 abB4 abC
Resultado en docs/verificacion/<nombre>_<sello>.json
"""
import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ENS = RAIZ / "data" / "ensayos"


def leer(f):
    with open(f, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def resumen(etiqueta, fase):
    ff = sorted(ENS.glob(f"variable_{etiqueta}_*_fases.csv"))[-1]
    fb = sorted(ENS.glob(f"bucle_{etiqueta}_*.csv"))[-1]
    F = leer(ff)
    i = [r["fase"] for r in F].index(fase)
    t_corte = F[i]["ts_utc"]
    R = [r for r in leer(fb) if r["ts_utc"] < t_corte]
    carga = [r for r in R if r["fase"] and not r["fase"].startswith(("reposo", "enfriamiento", "fin", "corte")) and not r["fase"].endswith("_0")]
    num = lambda k: [float(r[k]) for r in carga if r[k]]
    T, lim = num("T"), num("limite")
    Tt = [float(r["T"]) for r in R if r["T"]]
    picos = [dict(s=float(R[k]["s"]), antes=Tt[k - 1], T=Tt[k], despues=Tt[k + 1], fase=R[k]["fase"])
             for k in range(1, len(Tt) - 1) if Tt[k] - Tt[k - 1] > 12 and Tt[k] - Tt[k + 1] > 12]
    cambios = sum(1 for a, b in zip(R, R[1:]) if a["limite"] != b["limite"])
    return dict(etiqueta=etiqueta, ficheros=[ff.name, fb.name], trabajo=float(F[i]["trabajo"]), segundos_carga=len(T),
                segundos_T94=sum(t >= 94 for t in T), segundos_T90=sum(t >= 90 for t in T), T_max=max(T),
                pct_bajo_90=round(100 * sum(t < 90 for t in T) / len(T), 2), limite_medio=round(sum(lim) / len(lim), 2),
                limites_usados=sorted({float(x) for x in lim}), cambios_de_limite=cambios,
                rpm_media=round(sum(num("rpm")) / len(num("rpm")), 1), P_media=round(sum(num("P")) / len(num("P")), 2),
                picos_de_un_segundo=picos)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fase", required=True)
    ap.add_argument("--nombre", default="comparacion_tramo")
    ap.add_argument("etiquetas", nargs="+")
    a = ap.parse_args()
    rs = [resumen(e, a.fase) for e in a.etiquetas]
    ref = rs[0]["trabajo"]
    for r in rs:
        r["perdida_trabajo_pct"] = round(100 * (1 - r["trabajo"] / ref), 2)
    out = RAIZ / "docs" / "verificacion" / f"{a.nombre}_{datetime.now():%Y%m%d_%H%M}.json"
    out.write_text(json.dumps({"hasta_fase": a.fase, "referencia": a.etiquetas[0], "ensayos": rs}, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rs:
        print(f"{r['etiqueta']:6s} pérdida {r['perdida_trabajo_pct']:5.1f} %  s>=94 {r['segundos_T94']:3d}  T máx {r['T_max']:.0f}  "
              f"límite medio {r['limite_medio']}  límites {r['limites_usados']}  picos de 1 s {len(r['picos_de_un_segundo'])}")
    print("guardado en", out)


if __name__ == "__main__":
    main()
