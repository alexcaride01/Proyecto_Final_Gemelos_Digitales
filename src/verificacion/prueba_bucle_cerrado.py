"""Prueba del bucle cerrado (Fase 3). Lanza un ensayo de carga con el control en el modo pedido y registra lo que hace.

Fija el modo del control en gd/pc1/config (automatico, recomendacion o apagado), lanza src/ensayos/ensayo_escalones.py
con los argumentos que siguen a --, y cada segundo guarda del bus la temperatura, la potencia, la frecuencia, el
ventilador, la carga, la predicción a 30 s, el estado del modelo, el estado del control y el límite aplicado. También
guarda cada orden del control (gd/pc1/evento/control) y cada alerta.
Al terminar, o si se interrumpe, pasa el control a apagado (vuelta al 100 %), comprueba que el límite vuelve al 100 % y
deja el control en recomendación.

Indicadores (durante la carga).
- Segundos con T de 94 °C o más (freno térmico del firmware, el throttling que se quiere evitar) y episodios de 90 °C.
- Temperatura máxima, potencia, frecuencia y RPM medios, límite mínimo alcanzado y número de órdenes.
- REQ-0030, tiempo desde que llega la primera predicción de 88 °C o más hasta que llega la orden del control.
- Trabajo realizado (columna trabajo del fichero de fases), para comparar el rendimiento entre dos ensayos iguales.
Uso.
  .venv\\Scripts\\python.exe src\\verificacion\\prueba_bucle_cerrado.py --modo automatico --etiqueta bc1 --
      --perfil escalones --niveles 100 --reposo 60 --meseta 240 --enfriamiento 120 --corte-sostenido 10
"""
import argparse
import csv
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

CAMPOS = {"T": "PC1.CPU.temperature", "P": "PC1.CPU.power", "f": "PC1.CPU.clock.pcore", "rpm": "PC1.FAN1.rpm",
          "carga": "PC1.CPU.load", "limite": "PC1.CPU.powerlimit.command.feedback", "T30": "GD.PC1.temperature.forecast30",
          "T30s": "GD.PC1.temperature.forecast30.subir", "modelo": "GD.PC1.model.estado", "control": "GD.PC1.control.estado",
          "modo": "GD.PC1.control.modo", "fase": "GD.PC1.ensayo.fase"}
UMBRAL_BAJAR, T_FRENO, T_EPISODIO = 88.0, 94.0, 90.0


class Registro:
    def __init__(self):
        self.ult, self.eventos, self.alertas = {}, [], []
        self.t_primera_T30 = None
        self.ms_modelo = []           # milisegundos por ciclo del servicio del modelo (latido), para vigilar su carga
        self.lock = threading.Lock()

    def al_tag(self, tema, d):
        with self.lock:
            self.ult[d.get("t")] = d.get("v")
            if (d.get("t") == CAMPOS["T30"] and d.get("v") is not None and d["v"] >= UMBRAL_BAJAR
                    and self.t_primera_T30 is None):
                self.t_primera_T30 = time.perf_counter()

    def al_latido_modelo(self, tema, d):
        if isinstance(d.get("ms"), (int, float)):
            with self.lock:
                self.ms_modelo.append(d["ms"])

    def al_evento(self, tema, d):
        with self.lock:
            self.eventos.append(dict(d, recibido=time.perf_counter()))

    def al_alerta(self, tema, d):
        with self.lock:
            self.alertas.append(d)

    def fila(self):
        with self.lock:
            return {k: self.ult.get(t) for k, t in CAMPOS.items()}


def fijar_modo(bus, reg, modo, espera=8, estrategia=None):
    bus.publicar("gd/pc1/config", {"control": {"modo": modo, **({"estrategia": estrategia} if estrategia else {})}}, retenido=True)
    fin = time.time() + espera
    while time.time() < fin:
        if reg.fila()["modo"] == modo:
            return True
        time.sleep(0.2)
    return False


def resumir(filas, fases_f, reg, t0_perf):
    carga = [f for f in filas if f["fase"] and not str(f["fase"]).startswith(("reposo", "enfriamiento", "fin", "corte"))
             and not str(f["fase"]).endswith("_0")]
    def num(k, fs=carga):
        return [float(f[k]) for f in fs if f[k] is not None]
    T = num("T")
    episodios, dentro = 0, False
    for x in T:
        if x >= T_EPISODIO and not dentro:
            episodios += 1
        dentro = x >= T_EPISODIO
    media = lambda v: round(sum(v) / len(v), 2) if v else None
    ordenes = [e for e in reg.eventos if e.get("modo") == "automatico"]
    bajadas = [e for e in ordenes if e.get("anterior") is not None and e["nuevo"] < e["anterior"]]
    lat = None
    if reg.t_primera_T30 is not None and bajadas:
        lat = round(bajadas[0]["recibido"] - reg.t_primera_T30, 2)
    trabajo = tiempo_tarea = None
    if fases_f and fases_f.exists():
        with open(fases_f, encoding="utf-8") as fh:
            ult = list(csv.DictReader(fh))
        if ult and "trabajo" in ult[-1]:
            trabajo = float(ult[-1]["trabajo"])
        if ult and ult[-1].get("segundos_tarea"):          # carga real, tiempo de la tarea fija (02/12)
            tiempo_tarea = float(ult[-1]["segundos_tarea"])
    lim = num("limite")
    return dict(segundos_carga=len(carga), T_max=max(T) if T else None, segundos_T94=sum(x >= T_FRENO for x in T),
                segundos_T90=sum(x >= T_EPISODIO for x in T), episodios_90=episodios, P_media=media(num("P")),
                pct_bajo_objetivo=round(100 * sum(x < T_EPISODIO for x in T) / len(T), 2) if T else None,
                episodios_94=sum(1 for a, b in zip([0.0] + T, T) if b >= T_FRENO and a < T_FRENO),
                f_media=media(num("f")), rpm_media=media(num("rpm")), limite_min=min(lim) if lim else None,
                limite_medio=media(lim), ordenes=len(ordenes), bajadas=len(bajadas),
                s_hasta_orden_desde_T30_88=lat, cumple_REQ_0030=None if lat is None else lat < 2.0,
                trabajo_millones_it=trabajo, tiempo_tarea_s=tiempo_tarea,
                recomendaciones=sum(1 for f in filas if f["control"] == "recomendando"))


def main():
    if "--" in sys.argv:
        i = sys.argv.index("--")
        propios, ensayo = sys.argv[1:i], sys.argv[i + 1:]
    else:
        propios, ensayo = sys.argv[1:], []
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["automatico", "recomendacion", "apagado"], default="automatico")
    ap.add_argument("--etiqueta", default="bc")
    ap.add_argument("--estrategia", choices=["reglas", "predictivo"], default=None, help="estrategia del control (02/12)")
    ap.add_argument("--carga", choices=["sintetica", "real"], default="sintetica",
                    help="sintetica, ensayo_escalones.py, o real, codificación con ffmpeg (carga_real.py)")
    a = ap.parse_args(propios)
    reg = Registro()
    bus = gdbus.Servicio(f"prueba-bucle-{a.etiqueta}", "IHM", {"gd/pc1/tag/#": reg.al_tag, "gd/pc1/gd/#": reg.al_tag,
                                                               "gd/pc1/evento/control": reg.al_evento,
                                                               "gd/pc1/alerta": reg.al_alerta,
                                                               "gd/pc1/latido/modelo": reg.al_latido_modelo})
    bus.arrancar()
    time.sleep(3)
    f0 = reg.fila()
    assert f0["limite"] == 100, f"el límite no está al 100 % antes de empezar ({f0['limite']})"
    assert fijar_modo(bus, reg, a.modo, estrategia=a.estrategia), "el control no confirmó el modo"
    print(f"control en modo {a.modo}, ensayo {' '.join(ensayo)}", flush=True)
    sello = datetime.now().strftime("%Y%m%d_%H%M")
    out_csv = RAIZ / "data" / "ensayos" / f"bucle_{a.etiqueta}_{sello}.csv"
    filas, fases_f = [], None
    t0 = time.perf_counter()
    script = "carga_real.py" if a.carga == "real" else "ensayo_escalones.py"
    proc = subprocess.Popen([sys.executable, str(RAIZ / "src" / "ensayos" / script), "--etiqueta", a.etiqueta]
                            + ensayo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})

    def leer_salida():
        nonlocal fases_f
        for linea in proc.stdout:
            print("   ensayo |", linea.rstrip(), flush=True)
            if "Fases guardadas en" in linea:
                fases_f = Path(linea.split("Fases guardadas en", 1)[1].strip())
    hilo = threading.Thread(target=leer_salida, daemon=True)
    hilo.start()
    n_ev = 0
    try:
        with open(out_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["ts_utc", "s"] + list(CAMPOS))
            w.writeheader()
            proximo = time.perf_counter()
            while proc.poll() is None:
                fila = dict(ts_utc=gdbus.ahora_iso(), s=round(time.perf_counter() - t0, 1), **reg.fila())
                filas.append(fila)
                w.writerow(fila)
                fh.flush()
                while n_ev < len(reg.eventos):
                    e = reg.eventos[n_ev]
                    print(f"   control | {e.get('anterior')} a {e.get('nuevo')} %, {e.get('motivo')}", flush=True)
                    n_ev += 1
                if len(filas) % 30 == 0:
                    print(f"   {fila['s']:6.0f} s  fase {fila['fase']}  T {fila['T']}  T30 {fila['T30']}  P {fila['P']}  "
                          f"límite {fila['limite']}  control {fila['control']}", flush=True)
                proximo += 1.0
                time.sleep(max(0.0, proximo - time.perf_counter()))
    finally:
        if proc.poll() is None:
            proc.terminate()
        hilo.join(timeout=5)
        fijar_modo(bus, reg, "apagado", estrategia=a.estrategia)
        fin = time.time() + 15
        while time.time() < fin and reg.fila()["limite"] != 100:
            time.sleep(0.5)
        limite_final = reg.fila()["limite"]
        fijar_modo(bus, reg, "recomendacion", estrategia=a.estrategia)
        print(f"control en recomendación, límite final {limite_final}", flush=True)
    ms = sorted(reg.ms_modelo)
    res = dict(modo=a.modo, estrategia=a.estrategia, carga=a.carga, etiqueta=a.etiqueta, ensayo=" ".join(ensayo),
               ms_modelo=dict(medio=round(sum(ms) / len(ms), 1), p95=ms[int(0.95 * (len(ms) - 1))], max=ms[-1]) if ms else None, csv=str(out_csv.relative_to(RAIZ)),
               fases=str(fases_f.relative_to(RAIZ)) if fases_f else None, limite_final=limite_final,
               resumen=resumir(filas, fases_f, reg, t0),
               eventos=[{k: v for k, v in e.items() if k != "recibido"} for e in reg.eventos], alertas=reg.alertas)
    out = RAIZ / "docs" / "verificacion" / f"bucle_cerrado_{a.etiqueta}_{sello}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res["resumen"], ensure_ascii=False, indent=1))
    print("guardado en", out)
    bus.cerrar()


if __name__ == "__main__":
    main()
