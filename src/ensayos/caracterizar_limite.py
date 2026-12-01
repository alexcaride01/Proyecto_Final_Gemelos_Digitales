"""Caracterización del actuador (Fase 3). Frecuencia, potencia y temperatura frente al límite PROCTHROTTLEMAX.

Motivo. En la prueba de bucle cerrado bc2 (24/11) los límites del 90 y el 80 % no cambiaron la frecuencia (3220 MHz,
tope del modo eficiencia). Con el caso C (60 %, 2470 MHz) el tope parece proporcional al límite, de modo que habría
una zona muerta por encima del 78 %. Este ensayo mide el mapa real.

Parte A, con turbo. Para cada límite (100, 70, 85, 60, 75, 65, en orden alterno para repartir el calentamiento del
disipador) fija el límite en reposo, aplica 60 s de carga del 100 % y deja 120 s de reposo al 100 % para que se recupere
el presupuesto de turbo.
Parte B, en meseta. Carga sostenida con el límite al 100 % durante 150 s (turbo y después PL1), 70 % 60 s, 60 % 60 s y
100 % 30 s. Mide además el retardo entre la orden y el cambio de frecuencia.

Las órdenes se publican como el control (usuario CONTROL) en gd/pc1/cmd/powerlimit, y el conector las valida y aplica
con su lista blanca de 60 a 100 %. El control debe estar en modo recomendación para que no intervenga. El vigilante sigue
activo. Seguridad igual que en ensayo_escalones.py, corte de la carga a 95 °C sostenidos 10 s o sin datos 10 s, y al
terminar o si se interrumpe deja el 100 % y lo comprueba.
Uso. .venv\\Scripts\\python.exe src\\ensayos\\caracterizar_limite.py
Salida. data/ensayos/caracterizacion_<sello>.csv y docs/ensayos/caracterizacion_<sello>.json
"""
import csv
import json
import multiprocessing as mp
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "comun"))
sys.path.insert(0, str(RAIZ / "src" / "ensayos"))
import gdbus  # noqa: E402
from ensayo_escalones import mantener_despierto, sin_ecoqos, trabajador  # noqa: E402

LIMITES_A = (100, 70, 85, 60, 75, 65)
CARGA_A, REPOSO_A, REPOSO_INI = 60, 120, 120
PLAN_B = ((100, 150), (70, 60), (60, 60), (100, 30))
T_CORTE, CORTE_S = 95.0, 10
TAGS = {"T": "PC1.CPU.temperature", "P": "PC1.CPU.power", "f": "PC1.CPU.clock.pcore", "rpm": "PC1.FAN1.rpm",
        "carga": "PC1.CPU.load", "limite": "PC1.CPU.powerlimit.command.feedback"}


class Estado:
    def __init__(self):
        self.v, self.t = {}, {}
        self.lock = threading.Lock()

    def al_tag(self, tema, d):
        with self.lock:
            self.v[d.get("t")] = d.get("v")
            self.t[d.get("t")] = time.monotonic()

    def get(self, k):
        with self.lock:
            return self.v.get(TAGS[k])

    def edad_T(self):
        with self.lock:
            return time.monotonic() - self.t.get(TAGS["T"], -1e9)


def main():
    est = Estado()
    bus = gdbus.Servicio("caracterizacion", "CONTROL", {"gd/pc1/tag/#": est.al_tag, "gd/pc1/gd/GD.PC1.control.modo": est.al_tag})
    bus.arrancar()
    time.sleep(3)
    modo = est.v.get("GD.PC1.control.modo")
    assert modo == "recomendacion", f"el control debe estar en recomendación (está en {modo})"
    assert est.get("limite") == 100, f"el límite no está al 100 % ({est.get('limite')})"
    print(f"Equipo despierto {mantener_despierto()}, EcoQoS excluido {sin_ecoqos()}", flush=True)
    seq = [0]
    sello = datetime.now().strftime("%Y%m%d_%H%M")
    out_csv = RAIZ / "data" / "ensayos" / f"caracterizacion_{sello}.csv"
    nivel, activo = mp.Value("i", 0), mp.Value("b", True)
    trabajo = mp.Array("d", mp.cpu_count(), lock=False)
    procs = [mp.Process(target=trabajador, args=(nivel, activo, trabajo, i), daemon=True) for i in range(mp.cpu_count())]
    for p in procs:
        p.start()
    import potencia                    # los trabajadores ya arrancados siguen en prioridad normal, como una carga real
    print(f"prioridad alta del ensayo {potencia.subir_prioridad()}", flush=True)
    filas, corte = [], [False]
    fase, pedido = ["inicio"], [100]
    t0 = time.monotonic()

    def marcar(nombre):
        fase[0] = nombre
        seq[0] += 1
        bus.publicar("gd/pc1/gd/GD.PC1.ensayo.fase", {"t": "GD.PC1.ensayo.fase", "v": nombre, "q": 0, "k": 0,
                                                       "ts": gdbus.ahora_iso(), "src": "real", "seq": seq[0]}, retenido=True)
        print(f"{gdbus.ahora_iso()}  fase {nombre}  T {est.get('T')}", flush=True)

    def limite(v, espera=6):
        pedido[0] = v
        bus.publicar("gd/pc1/cmd/powerlimit", {"v": int(v), "id": uuid.uuid4().hex[:8], "ts": gdbus.ahora_iso(),
                                               "motivo": "caracterización del actuador"})
        fin = time.monotonic() + espera
        while time.monotonic() < fin:
            if est.get("limite") == v:
                return True
            time.sleep(0.2)
        print(f"  aviso, la realimentación no confirma el {v} %", flush=True)
        return False

    def esperar(seg, n_carga, fh, w):
        """Mantiene la fase seg segundos, registra cada segundo y aplica el corte de seguridad."""
        nivel.value = 0 if corte[0] else n_carga
        fin, caliente = time.monotonic() + seg, 0
        while time.monotonic() < fin:
            fila = dict(ts_utc=gdbus.ahora_iso(), s=round(time.monotonic() - t0, 1), fase=fase[0], pedido=pedido[0],
                        nivel=nivel.value, trabajo=round(sum(trabajo), 3), **{k: est.get(k) for k in TAGS})
            filas.append(fila)
            w.writerow(fila)
            fh.flush()
            T = est.get("T")
            caliente = caliente + 1 if (T is not None and T >= T_CORTE) else 0
            if nivel.value > 0 and (caliente > CORTE_S or est.edad_T() > 10):
                nivel.value = 0
                corte[0] = True
                marcar("corte_seguridad_" + ("temperatura" if caliente > CORTE_S else "sin_datos"))
            time.sleep(max(0.0, 1.0 - (time.monotonic() - t0) % 1.0))

    try:
        with open(out_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["ts_utc", "s", "fase", "pedido", "nivel", "trabajo"] + list(TAGS))
            w.writeheader()
            marcar("car_reposo")
            esperar(REPOSO_INI, 0, fh, w)
            for L in LIMITES_A:
                limite(L)
                marcar(f"car_turbo_{L}")
                esperar(CARGA_A, 100, fh, w)
                limite(100)
                marcar(f"car_reposo_{L}")
                esperar(REPOSO_A, 0, fh, w)
            for L, seg in PLAN_B:
                limite(L)
                marcar(f"car_meseta_{L}")
                esperar(seg, 100, fh, w)
            limite(100)
            marcar("car_enfriamiento")
            esperar(60, 0, fh, w)
            marcar("fin")
    finally:
        nivel.value = 0
        activo.value = False
        for p in procs:
            p.terminate()
        ok = limite(100, espera=10)
        print(f"límite final {est.get('limite')} (confirmado {ok})", flush=True)
    res = resumir(filas)
    out = RAIZ / "docs" / "ensayos" / f"caracterizacion_{sello}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(csv=str(out_csv.relative_to(RAIZ)), corte=corte[0], **res), ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    print("guardado en", out)
    bus.cerrar()


def resumir(filas):
    import pandas as pd
    d = pd.DataFrame(filas)
    for c in ("T", "P", "f", "rpm", "limite", "trabajo"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    turbo = {}
    for L in LIMITES_A:
        x = d[d.fase == f"car_turbo_{L}"].reset_index(drop=True)
        if len(x) < 20:
            continue
        v = x.iloc[5:55]                         # sin los primeros segundos de arranque
        dt = (x.s.iloc[-1] - x.s.iloc[5])
        turbo[str(L)] = dict(limite_aplicado=float(v.limite.median()), f_media=round(v.f.mean()), f_max=round(v.f.max()),
                             P_media=round(v.P.mean(), 1), P_max=round(v.P.max(), 1), T_inicio=float(x["T"].iloc[0]),
                             T_max=float(x["T"].max()), s_T94=int((x["T"] >= 94).sum()),
                             trabajo_por_s=round((x.trabajo.iloc[-1] - x.trabajo.iloc[5]) / dt, 2) if dt > 0 else None)
    meseta = {}
    for L, seg in PLAN_B:
        x = d[d.fase == f"car_meseta_{L}"].reset_index(drop=True)
        if len(x) < 15:
            continue
        v = x.iloc[-30:] if seg >= 60 else x.iloc[-15:]
        retardo = None
        if L < 100:
            f0 = x.f.iloc[:3].mean()
            cambio = x.index[(x.f - f0).abs() > 150]
            retardo = float(x.s.iloc[cambio[0]] - x.s.iloc[0]) if len(cambio) else None
        meseta[f"{L}_{seg}"] = dict(f_media=round(v.f.mean()), P_media=round(v.P.mean(), 1), T_media=round(v["T"].mean(), 1),
                                    trabajo_por_s=round((v.trabajo.iloc[-1] - v.trabajo.iloc[0]) / (v.s.iloc[-1] - v.s.iloc[0]), 2),
                                    s_hasta_cambio_frecuencia=retardo)
    return dict(turbo=turbo, meseta=meseta)


if __name__ == "__main__":
    mp.freeze_support()
    main()
