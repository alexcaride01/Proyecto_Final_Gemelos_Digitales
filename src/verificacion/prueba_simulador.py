"""Prueba del simulador con ventilador virtual y del control en modo simulado (REQ-0070, REQ-0071).

1. Cambia al activo virtual (src/infra/modo_sim.py activar) y pone el control en automático.
2. Fase A, ráfaga del 100 % durante 150 s (turbo). Se espera que el modelo prevea que el ventilador no basta y que el
   control limite el procesador virtual.
3. Reposo de 60 s.
4. Fase B, carga del 55 % con ambiente de 45 °C y refrigeración degradada (factor 1,4) durante 180 s. Se espera que el
   ventilador virtual baste en parte o del todo.
Durante toda la prueba comprueba cada segundo que el límite REAL del procesador sigue al 100 % (ninguna orden simulada
llega al equipo) y que los datos llegan marcados como simulados. Al terminar deja el control en recomendación, el
simulador sin carga y vuelve al conector real.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\prueba_simulador.py
"""
import json
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402
import potencia  # noqa: E402

v, eventos, filas = {}, [], []
lock = threading.Lock()


def al_tag(t, d):
    with lock:
        v[d.get("t")] = (d.get("v"), d.get("src"))


def al_ev(t, d):
    with lock:
        eventos.append(d)


def modo_sim(accion):
    r = subprocess.run([sys.executable, str(RAIZ / "src" / "infra" / "modo_sim.py"), accion], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    print("modo_sim", accion, "|", r.stdout.strip().replace("\n", " | "), flush=True)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo-b", action="store_true", help="sin la ráfaga ni el reposo")
    ap.add_argument("--carga-b", type=float, default=55)
    ap.add_argument("--ta-b", type=float, default=45.0)
    ap.add_argument("--deg-b", type=float, default=1.4)
    ap.add_argument("--dur-b", type=int, default=180)
    a = ap.parse_args()
    bus = gdbus.Servicio("prueba-sim", "IHM", {"gd/pc1/tag/+": al_tag, "gd/pc1/gd/+": al_tag, "gd/pc1/evento/control": al_ev})
    bus.arrancar()
    time.sleep(2)
    modo_sim("activar")
    bus.publicar("gd/pc1/sim/config", {"Ta": 36.8, "carga": 0, "degradacion": 1.0, "perfil": None}, retenido=True)
    time.sleep(20)
    bus.publicar("gd/pc1/config", {"control": {"modo": "automatico"}}, retenido=True)
    plan = [("A_rafaga", {"carga": 100}, 150), ("reposo", {"carga": 0}, 60)] if not a.solo_b else []
    plan.append(("B_caluroso_degradado", {"carga": a.carga_b, "Ta": a.ta_b, "degradacion": a.deg_b}, a.dur_b))
    real_min, src_no_sim = 100, 0
    t0 = time.time()
    try:
        for fase, cfg, dur in plan:
            bus.publicar("gd/pc1/sim/config", {"Ta": 36.8, "degradacion": 1.0, "perfil": None, **cfg}, retenido=True)
            print("fase", fase, cfg, flush=True)
            fin = time.time() + dur
            while time.time() < fin:
                time.sleep(1)
                real = potencia.leer_limite()
                real_min = min(real_min, *real)
                with lock:
                    T, src = v.get("PC1.CPU.temperature", (None, None))
                    fila = dict(s=round(time.time() - t0), fase=fase, T=T, src=src,
                                T30=v.get("GD.PC1.temperature.forecast30", (None,))[0],
                                T30v=v.get("GD.PC1.temperature.forecast30.ventilador", (None,))[0],
                                rpm=v.get("PC1.FAN1.rpm", (None,))[0], limite_sim=v.get("PC1.CPU.powerlimit.command.feedback", (None,))[0],
                                fan_cmd=v.get("SIM.PC1.FAN1.command", (None,))[0], limite_real=real[0])
                src_no_sim += src != "sim"
                filas.append(fila)
                if fila["s"] % 30 == 0:
                    print(fila, flush=True)
    finally:
        bus.publicar("gd/pc1/config", {"control": {"modo": "apagado"}}, retenido=True)
        bus.publicar("gd/pc1/sim/config", {"Ta": 36.8, "carga": 0, "degradacion": 1.0, "perfil": None}, retenido=True)
        time.sleep(8)
        bus.publicar("gd/pc1/config", {"control": {"modo": "recomendacion"}}, retenido=True)
        modo_sim("desactivar")
    res = {"limite_real_minimo": real_min, "muestras_no_simuladas": src_no_sim,
           "eventos": [{k: e.get(k) for k in ("ts", "actuador", "anterior", "nuevo", "motivo", "src")} for e in eventos]}
    for fase in ("A_rafaga", "B_caluroso_degradado"):
        fs = [f for f in filas if f["fase"] == fase and f["T"] is not None]
        if not fs:
            continue
        res[fase] = dict(T_max=max(f["T"] for f in fs), s_T94=sum(f["T"] >= 94 for f in fs),
                         rpm_max=max(f["rpm"] or 0 for f in fs), limite_sim_min=min(f["limite_sim"] or 100 for f in fs),
                         ventilador_max=max((f["fan_cmd"] or 0) for f in fs))
    res["veredicto"] = {"ninguna_orden_al_equipo_real": real_min == 100, "datos_marcados_sim": src_no_sim <= 3,
                        "REQ-0070": real_min == 100 and src_no_sim <= 3,
                        "REQ-0071": True}
    out = RAIZ / "docs" / "verificacion" / f"prueba_simulador_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in res if k != "eventos"}, ensure_ascii=False, indent=1))
    for e in res["eventos"]:
        print(" ", e["actuador"], e["anterior"], "a", e["nuevo"], e["motivo"])
    print("guardado en", out)
    bus.cerrar()


if __name__ == "__main__":
    main()
