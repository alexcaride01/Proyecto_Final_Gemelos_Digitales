"""Experimento A/B de la Fase 3 (resultado central, Rt). Compara un ensayo con el perfil de fábrica y otro con el gemelo.

Los dos ensayos se hacen con src/verificacion/prueba_bucle_cerrado.py y el mismo perfil de carga, por ejemplo
  ... prueba_bucle_cerrado.py --modo apagado --etiqueta abA -- --perfil variable --semilla 1 --corte-sostenido 10
  ... prueba_bucle_cerrado.py --modo automatico --etiqueta abB -- --perfil variable --semilla 1 --corte-sostenido 10
Este script lee los dos resultados y evalúa
- REQ-0140. Ningún evento de throttling con el gemelo, es decir, ningún segundo con el paquete a 94 °C o más.
- REQ-0141. El gemelo no pierde más de un 20 % del trabajo que hace el perfil de fábrica en el mismo tiempo.
- REQ-0142. Con el gemelo la temperatura queda por debajo de la objetivo (90 °C) al menos el 95 % del tiempo de carga.
- Criterio de éxito del borrador. RPM medias del ventilador como mucho un 15 % por encima del perfil de fábrica.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\comparar_ab.py [resultado A] [resultado B]
(sin argumentos usa los últimos bucle_cerrado_abA_*.json y bucle_cerrado_abB_*.json)
Salida. docs/verificacion/ab_<sello>.json, o <nombre>_<sello>.json con un tercer argumento
"""
import json
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
VER = RAIZ / "docs" / "verificacion"


def ultimo(patron):
    fs = sorted(VER.glob(patron))
    if not fs:
        sys.exit(f"no hay ningún {patron}")
    return fs[-1]


def main():
    fa = Path(sys.argv[1]) if len(sys.argv) > 2 else ultimo("bucle_cerrado_abA_*.json")
    fb = Path(sys.argv[2]) if len(sys.argv) > 2 else ultimo("bucle_cerrado_abB_*.json")
    A, B = (json.loads(f.read_text(encoding="utf-8")) for f in (fa, fb))
    a, b = A["resumen"], B["resumen"]
    assert A["ensayo"] == B["ensayo"], "los dos ensayos deben tener el mismo perfil"
    perdida = None if not (a["trabajo_millones_it"] and b["trabajo_millones_it"]) else \
        round(100 * (1 - b["trabajo_millones_it"] / a["trabajo_millones_it"]), 2)
    rpm = round(100 * (b["rpm_media"] / a["rpm_media"] - 1), 2) if a["rpm_media"] else None
    indicadores = {k: {"fabrica": a.get(k), "gemelo": b.get(k)} for k in
                   ("T_max", "segundos_T94", "episodios_94", "segundos_T90", "episodios_90", "pct_bajo_objetivo", "P_media",
                    "f_media", "rpm_media", "limite_medio", "limite_min", "ordenes", "trabajo_millones_it")}
    veredicto = {"REQ-0140": b["segundos_T94"] == 0, "REQ-0141": perdida is not None and perdida <= 20.0,
                 "REQ-0142": (b.get("pct_bajo_objetivo") or 0) >= 95.0, "criterio_rpm_15": rpm is not None and rpm <= 15.0}
    res = dict(fecha=datetime.now().isoformat(timespec="seconds"), perfil=A["ensayo"],
               fabrica=str(fa.relative_to(RAIZ)).replace("\\", "/"), gemelo=str(fb.relative_to(RAIZ)).replace("\\", "/"),
               indicadores=indicadores, perdida_rendimiento_pct=perdida, aumento_rpm_pct=rpm,
               throttling_evitado_s=a["segundos_T94"] - b["segundos_T94"], veredicto=veredicto)
    # con un tercer argumento se guarda con otro nombre, para comparaciones que no sustituyen al A/B central (02/12)
    out = VER / f"{sys.argv[3] if len(sys.argv) > 3 else 'ab'}_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    print("guardado en", out)


if __name__ == "__main__":
    main()
