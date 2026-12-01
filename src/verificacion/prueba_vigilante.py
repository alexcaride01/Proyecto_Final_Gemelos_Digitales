"""Prueba de la vuelta a fábrica por el vigilante (REQ-0080). Fase 3.

Con el control en modo recomendación, pone el límite al 80 % con una orden manual y simula dos fallos del control.
1. Congelado (docker pause). Deja de emitir latido sin desconectarse del bus.
2. Muerte brusca (docker kill). El bus publica su última voluntad.
Mide el tiempo desde el fallo hasta que powercfg devuelve el 100 %. Al terminar vuelve a arrancar el control.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\prueba_vigilante.py
"""
import json
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402

CONT = "gemelo-termico-control-1"
eventos = []


import potencia  # noqa: E402


def limite():
    """Mínimo de las tres clases de núcleo con cargador (desde el 24/11 se limitan todas)."""
    return potencia.leer_limite()[0]


bus = gdbus.Servicio("prueba-vigilante", "CONTROL", {"gd/pc1/evento/vigilante": lambda t, d: eventos.append(d)})
bus.arrancar()
time.sleep(2)


def poner(v):
    bus.publicar("gd/pc1/cmd/powerlimit", {"v": v, "id": uuid.uuid4().hex[:8], "ts": gdbus.ahora_iso(), "motivo": "prueba del vigilante"})
    fin = time.time() + 6
    while time.time() < fin:
        if limite() == v:
            return True
        time.sleep(0.2)
    return False


def caso(nombre, fallo, recuperar):
    assert poner(80), "no se pudo poner el 80 %"
    time.sleep(3)
    n0 = len(eventos)
    t0 = time.perf_counter()
    subprocess.run(["docker"] + fallo + [CONT], capture_output=True)
    t_fallo = time.perf_counter() - t0
    t100 = None
    while time.perf_counter() - t0 < 15:
        if limite() == 100:
            t100 = time.perf_counter() - t0
            break
        time.sleep(0.1)
    time.sleep(1)
    subprocess.run(["docker"] + recuperar + [CONT], capture_output=True)
    ev = eventos[n0] if len(eventos) > n0 else None
    r = dict(segundos_hasta_100=None if t100 is None else round(t100, 2), orden_docker_s=round(t_fallo, 2),
             cumple_REQ_0080=t100 is not None and t100 < 5, motivo_vigilante=ev and ev["motivo"], ms_escritura=ev and ev["ms"])
    print(f"{nombre:30s} {r}", flush=True)
    time.sleep(8)          # deja que el control vuelva a emitir su latido
    return r


res = {"control congelado (pause)": caso("control congelado (pause)", ["pause"], ["unpause"]),
       "control muerto (kill)": caso("control muerto (kill)", ["kill"], ["start"])}
res["limite_final"] = limite()
print("límite final", res["limite_final"])
out = RAIZ / "docs" / "verificacion" / f"prueba_vigilante_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print("guardado en", out)
bus.cerrar()
