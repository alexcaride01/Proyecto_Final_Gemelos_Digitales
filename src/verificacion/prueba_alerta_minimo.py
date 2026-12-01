"""Prueba de REQ-0034. Aviso en menos de 2 s cuando el límite está en el mínimo y la prevista sigue por encima del objetivo.

Se provoca la condición en el activo virtual, sin riesgo para el equipo. Objetivo de 75 °C y mínimo del 90 % (el control
baja enseguida al mínimo), carga del 100 %, ambiente de 50 °C y refrigeración degradada (factor 2), de modo que con
el límite en el mínimo la temperatura prevista sigue por encima de 75 °C. Se mide el tiempo desde que el bus muestra la
condición (límite aplicado en el mínimo y T30 por encima del objetivo) hasta que llega la alerta ALE-MINIMO.
Al terminar restaura la configuración (objetivo 90 °C, mínimo 60 %, modo recomendación) y vuelve al conector real.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\prueba_alerta_minimo.py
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

v, marcas = {}, {}
lock = threading.Lock()
T_OBJ, MINIMO = 75.0, 90


def al_tag(t, d):
    with lock:
        v[d.get("t")] = d.get("v")
        L, T30 = v.get("PC1.CPU.powerlimit.command.feedback"), v.get("GD.PC1.temperature.forecast30")
        if "condicion" not in marcas and L is not None and T30 is not None and L <= MINIMO and T30 > T_OBJ:
            marcas["condicion"] = time.perf_counter()


def al_alerta(t, d):
    with lock:
        if d.get("codigo") == "ALE-MINIMO" and "alerta" not in marcas:
            marcas["alerta"] = time.perf_counter()
            marcas["texto"] = d.get("texto")


def modo_sim(accion):
    r = subprocess.run([sys.executable, str(RAIZ / "src" / "infra" / "modo_sim.py"), accion], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    print("modo_sim", accion, "|", r.stdout.strip().replace("\n", " | "), flush=True)


def main():
    bus = gdbus.Servicio("prueba-minimo", "IHM", {"gd/pc1/tag/+": al_tag, "gd/pc1/gd/+": al_tag, "gd/pc1/alerta": al_alerta})
    bus.arrancar()
    time.sleep(2)
    modo_sim("activar")
    real_min = 100
    try:
        bus.publicar("gd/pc1/sim/config", {"Ta": 36.8, "carga": 0, "degradacion": 1.0, "perfil": None}, retenido=True)
        time.sleep(15)
        bus.publicar("gd/pc1/config", {"control": {"modo": "automatico", "T_obj": T_OBJ, "minimo": MINIMO}}, retenido=True)
        bus.publicar("gd/pc1/sim/config", {"Ta": 50.0, "carga": 100, "degradacion": 2.0, "perfil": None}, retenido=True)
        fin = time.time() + 180
        while time.time() < fin and "alerta" not in marcas:
            real_min = min(real_min, *potencia.leer_limite())
            time.sleep(0.5)
        time.sleep(5)
    finally:
        bus.publicar("gd/pc1/config", {"control": {"modo": "apagado", "T_obj": 90.0, "minimo": 60}}, retenido=True)
        bus.publicar("gd/pc1/sim/config", {"Ta": 36.8, "carga": 0, "degradacion": 1.0, "perfil": None}, retenido=True)
        time.sleep(6)
        bus.publicar("gd/pc1/config", {"control": {"modo": "recomendacion", "T_obj": 90.0, "minimo": 60}}, retenido=True)
        modo_sim("desactivar")
    lat = None if not ("alerta" in marcas and "condicion" in marcas) else round(marcas["alerta"] - marcas["condicion"], 2)
    res = dict(T_obj=T_OBJ, minimo=MINIMO, s_hasta_alerta=lat, texto=marcas.get("texto"), limite_real_minimo=real_min,
               veredicto={"REQ-0034": lat is not None and lat < 2.0, "equipo_real_intacto": real_min == 100})
    print(json.dumps(res, ensure_ascii=False, indent=1))
    out = RAIZ / "docs" / "verificacion" / f"prueba_alerta_minimo_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("guardado en", out)
    bus.cerrar()


if __name__ == "__main__":
    main()
