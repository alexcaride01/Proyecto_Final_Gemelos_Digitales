"""Compara el ensayo con carga real (codificación con ffmpeg) de fábrica y con el gemelo (02/12/2026).

La pérdida de rendimiento es lo que tarda de más la misma tarea fija con el gemelo frente al perfil de fábrica. Se
separa la codificación larga (render) de las ráfagas cortas, con el tiempo de cada una sacado del fichero de fases.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\comparar_carga_real.py [etiqueta de fábrica] [etiqueta del gemelo]
Resultado en docs/verificacion/comparacion_carga_real_<sello>.json
"""
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
VER = RAIZ / "docs" / "verificacion"


def tiempos(fases_csv):
    """Segundos de codificación de cada tarea, de la columna acumulada segundos_tarea."""
    with open(RAIZ / fases_csv, encoding="utf-8") as fh:
        F = list(csv.DictReader(fh))
    out = {}
    for a, b in zip(F, F[1:]):
        if a["fase"] == "render" or a["fase"].startswith("rafaga_"):
            out[a["fase"]] = round(float(b["segundos_tarea"]) - float(a["segundos_tarea"]), 2)
    return out


def main():
    eta = sys.argv[1] if len(sys.argv) > 2 else "realA"
    etb = sys.argv[2] if len(sys.argv) > 2 else "realB"
    da, db = (json.loads(sorted(VER.glob(f"bucle_cerrado_{e}_*.json"))[-1].read_text(encoding="utf-8")) for e in (eta, etb))
    ta, tb = tiempos(da["fases"]), tiempos(db["fases"])
    ra, rb = da["resumen"], db["resumen"]
    raf = lambda t: round(sum(v for k, v in t.items() if k.startswith("rafaga_")), 2)
    res = {
        "tarea": "codificación x264 de 7200 fotogramas 1080p, una larga de 4500 y seis ráfagas de 450 con 20 s de descanso",
        "fabrica": {"etiqueta": eta, "tiempo_tarea_s": ra["tiempo_tarea_s"], "render_s": ta.get("render"), "rafagas_s": raf(ta),
                    **{k: ra[k] for k in ("segundos_T94", "episodios_94", "segundos_T90", "T_max", "pct_bajo_objetivo", "rpm_media", "P_media")}},
        "gemelo": {"etiqueta": etb, "estrategia": db.get("estrategia"), "tiempo_tarea_s": rb["tiempo_tarea_s"], "render_s": tb.get("render"),
                   "rafagas_s": raf(tb), "ordenes": rb["ordenes"], "limite_medio": rb["limite_medio"], "ms_modelo": db.get("ms_modelo"),
                   **{k: rb[k] for k in ("segundos_T94", "episodios_94", "segundos_T90", "T_max", "pct_bajo_objetivo", "rpm_media", "P_media")}},
    }
    res["perdida_tiempo_pct"] = round(100 * (rb["tiempo_tarea_s"] / ra["tiempo_tarea_s"] - 1), 2)
    res["perdida_render_pct"] = round(100 * (tb["render"] / ta["render"] - 1), 2)
    res["perdida_rafagas_pct"] = round(100 * (raf(tb) / raf(ta) - 1), 2)
    res["aumento_rpm_pct"] = round(100 * (rb["rpm_media"] / ra["rpm_media"] - 1), 2)
    res["veredicto"] = {"REQ-0140": rb["segundos_T94"] == 0, "REQ-0141": res["perdida_tiempo_pct"] <= 20,
                        "REQ-0142": rb["pct_bajo_objetivo"] >= 95, "criterio_rpm_15": res["aumento_rpm_pct"] <= 15}
    out = VER / f"comparacion_carga_real_{datetime.now():%Y%m%d_%H%M}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("perdida_tiempo_pct", "perdida_render_pct", "perdida_rafagas_pct", "aumento_rpm_pct", "veredicto")}, ensure_ascii=False))
    print("guardado en", out)


if __name__ == "__main__":
    main()
