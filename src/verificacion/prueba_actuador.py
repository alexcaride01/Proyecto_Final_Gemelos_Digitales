"""Prueba del actuador real (Fase 3). Envía órdenes de límite como el servicio de control y comprueba la respuesta.

Casos. 90 % (se aplica), 55 % y 101 % (fuera de la lista blanca), 87,5 (no entero), orden caducada y vuelta al 100 %.
Mide el tiempo desde la orden hasta el resultado y hasta la realimentación. Al terminar, el límite queda al 100 %.
Uso. .venv\\Scripts\\python.exe src\\verificacion\\prueba_actuador.py
"""
import json
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
import gdbus  # noqa: E402

resultados, feedback = {}, []
evento = threading.Event()


def al_resultado(tema, d):
    resultados[d.get("id")] = (time.perf_counter(), d)
    evento.set()


def al_feedback(tema, d):
    feedback.append((time.perf_counter(), d.get("v")))


bus = gdbus.Servicio("prueba-actuador", "CONTROL", {"gd/pc1/cmd/powerlimit/resultado": al_resultado,
                                                     "gd/pc1/tag/PC1.CPU.powerlimit.command.feedback": al_feedback})
bus.arrancar()
time.sleep(2)


def orden(v, edad_s=0.0, esperar_feedback=None):
    id_ = uuid.uuid4().hex[:8]
    ts = (datetime.now(timezone.utc) - timedelta(seconds=edad_s)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    evento.clear()
    t0 = time.perf_counter()
    bus.publicar("gd/pc1/cmd/powerlimit", {"v": v, "id": id_, "ts": ts, "motivo": "prueba del actuador"})
    fin = t0 + 5
    while id_ not in resultados and time.perf_counter() < fin:
        evento.wait(0.1)
    if id_ not in resultados:
        return dict(pedido=v, respuesta=None)
    t1, d = resultados[id_]
    t_fb = None
    if esperar_feedback is not None:
        while time.perf_counter() < t0 + 8:
            f = [t for t, x in feedback if t >= t0 and x == esperar_feedback]
            if f:
                t_fb = round((f[0] - t0) * 1000)
                break
            time.sleep(0.05)
    return dict(pedido=v, ok=d["ok"], aplicado=d["aplicado"], motivo=d["motivo"], ms_escritura=d["ms"],
                ms_hasta_resultado=round((t1 - t0) * 1000), ms_hasta_realimentacion=t_fb)


casos = [("90 %", orden(90, esperar_feedback=90)), ("55 %, fuera de lista", orden(55)), ("101 %, fuera de lista", orden(101)),
         ("87,5, no entero", orden(87.5)), ("80 % caducada (30 s)", orden(80, edad_s=30)),
         ("vuelta al 100 %", orden(100, esperar_feedback=100))]
for nombre, r in casos:
    print(f"{nombre:24s} {r}")
out = RAIZ / "docs" / "verificacion" / f"prueba_actuador_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
out.write_text(json.dumps({n: r for n, r in casos}, ensure_ascii=False, indent=1), encoding="utf-8")
print("guardado en", out)
bus.cerrar()
