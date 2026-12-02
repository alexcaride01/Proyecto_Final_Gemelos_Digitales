# Genera la matriz de verificación y el informe de pruebas (paso 9 de la guía) a partir de docs/verificacion/matriz.json,
# de los requisitos activos de docs/requisitos/requisitos.json y de los resultados guardados en docs/verificacion y
# modelos/MOD-001. Comprueba que cada requisito activo está en la matriz y que las evidencias con clave coinciden con el
# resultado declarado. Uso. python docs/fuentes/generar_verificacion.py (tres pasadas para el índice)
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generar_conops as E  # noqa: E402

from docx import Document  # noqa: E402
from docx.shared import Cm, Pt  # noqa: E402

DOCS = E.DOCS
RAIZ = DOCS.parent
VER = DOCS / "verificacion"
M = json.loads((VER / "matriz.json").read_text(encoding="utf-8"))
R = json.loads((DOCS / "requisitos" / "requisitos.json").read_text(encoding="utf-8"))
REQS = [r for r in R["requisitos"] if r.get("estado") != "Retirado"]
COMP = {c["id"]: c["nombre"] for c in R["componentes"]}
VAL = json.loads(sorted((RAIZ / "modelos" / "MOD-001").glob("v*/validacion.json"))[-1].read_text(encoding="utf-8"))
OUT = DOCS / "Verificacion_Gemelo_Termico_Caride_Alex.docx"
VERSION = M["documento"]["version"]
METODO = {"D": "Demostración", "T": "Test", "A": "Análisis", "I": "Inspección"}
LUGAR = {"Des": "Desarrollo", "Lab": "Laboratorio", "Ope": "Operación"}
ESTADOS = ["Cumple", "Cumple en parte", "No cumple", "Pendiente"]
E.ETIQUETAS.update({"Cumple": (E.VERDE_CLARO, "166534"), "Cumple en parte": ("FEF9C3", "854D0E"),
                    "No cumple": (E.ROJO_CLARO, "991B1B"), "Pendiente": ("F1F5F9", E.NAVY),
                    "Mejora": (E.VERDE_CLARO, "166534"), "No mejora": (E.ROJO_CLARO, "991B1B")})
NUM = [0]


def f(x, d=1):
    return "" if x is None else f"{x:.{d}f}".replace(".", ",")


def pie(t):
    NUM[0] += 1
    return f"Tabla {NUM[0]}. {t}"


def leer(ruta):
    p = RAIZ / ruta
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() and p.suffix == ".json" else None


def valor(d, clave):
    """Recorre d con la clave separada por puntos. Los nombres de requisito llevan guion y no se parten."""
    partes, x = clave.split("."), d
    i = 0
    while i < len(partes):
        k = partes[i]
        while k not in x and i + 1 < len(partes):
            i += 1
            k = k + "." + partes[i]
        x = x[k]
        i += 1
    return x


def ultimo(patron):
    fs = sorted(VER.glob(patron))
    return fs[-1] if fs else None


def validacion_modelo():
    C = VAL["conjuntos"]
    val = {k: v["variantes"]["completo"]["h30"] for k, v in C.items() if v["rol"] == "validacion"}
    n = sum(v["n_transitorios"] for v in val.values())
    tm = sum(v["mae_modelo_transitorios"] * v["n_transitorios"] for v in val.values()) / n
    tp = sum(v["mae_persistencia_transitorios"] * v["n_transitorios"] for v in val.values()) / n
    tl = sum(v["mae_lineal_transitorios"] * v["n_transitorios"] for v in val.values()) / n
    gana = all(v["mae_modelo_transitorios"] < min(v["mae_persistencia_transitorios"], v["mae_lineal_transitorios"]) for v in val.values())
    return val, tm, tp, tl, gana


def resolver():
    """Resultado final de cada requisito, comprobando las evidencias con clave. Devuelve también los avisos."""
    avisos, res = [], {}
    faltan = [r["id"] for r in REQS if r["id"] not in M["requisitos"]]
    sobran = [k for k in M["requisitos"] if k not in {r["id"] for r in REQS}]
    if faltan or sobran:
        avisos.append(f"requisitos sin entrada en la matriz {faltan}, entradas sin requisito activo {sobran}")
    serv = ultimo("prueba_servicios_2*.json")
    for r in REQS:
        e = dict(M["requisitos"].get(r["id"], {"resultado": "Pendiente", "evidencias": []}))
        e["evidencias"] = list(e.get("evidencias", []))
        if r["id"] == "REQ-0021":
            _, tm, tp, tl, gana = validacion_modelo()
            e["resultado"] = "Cumple" if (tm < 3 and gana) else ("Cumple en parte" if gana else "No cumple")
            e["observaciones"] = (f"En los transitorios de validación el error a 30 s es de {f(tm, 2)} °C, frente a {f(tp, 2)} de la persistencia "
                                  f"y {f(tl, 2)} de la extrapolación lineal. El modelo mejora a las dos en todos los conjuntos"
                                  + ("." if tm < 3 else ", pero el error agregado queda algo por encima de 3 °C."))
        if r["id"] in ("REQ-0020", "REQ-0023") and serv:
            d = json.loads(serv.read_text(encoding="utf-8"))
            ok = d["veredicto"][r["id"]]
            s = d["senales"]["GD.PC1.temperature.forecast30" if r["id"] == "REQ-0020" else "GD.PC1.temperature.timetotarget"]
            e["resultado"] = "Cumple" if ok else "No cumple"
            e["evidencias"] = [{"fichero": str(serv.relative_to(RAIZ)).replace("\\", "/"), "clave": f"veredicto.{r['id']}",
                                "texto": f"{d['duracion_min']:.0f} min con carga, {s['n']} mensajes, periodo medio {f(s['periodo_medio'], 2)} s y percentil 99 de {f(s['periodo_p99'], 2)} s"}]
            e.pop("observaciones", None)
        for ev in e["evidencias"]:
            if not (RAIZ / ev["fichero"]).exists():
                avisos.append(f"{r['id']} evidencia inexistente {ev['fichero']}")
            elif ev.get("clave"):
                try:
                    v = valor(leer(ev["fichero"]), ev["clave"])
                except (KeyError, TypeError):
                    avisos.append(f"{r['id']} clave {ev['clave']} no encontrada en {ev['fichero']}")
                    continue
                if v is not True and e["resultado"] == "Cumple":
                    avisos.append(f"{r['id']} declarado Cumple pero {ev['clave']} vale {v}")
        res[r["id"]] = e
    return res, avisos


def anexo_evidencias(doc, res):
    """Anexo A, la matriz con el texto de cada evidencia y las observaciones."""
    E.H(doc, "Anexo A. Evidencia y observaciones por requisito")
    filas = []
    for r in REQS:
        e = res[r["id"]]
        ev = "; ".join(f"{x['texto']} ({Path(x['fichero']).name})" for x in e["evidencias"])
        obs = e.get("observaciones", "")
        filas.append([r["id"], (ev + (". " if ev and obs else "") + obs) or "Sin evidencia todavía."])
    E.T(doc, ["Requisito", "Evidencia y observaciones"], filas, [2.0, 14.4], pie=pie("Evidencia y observaciones de cada requisito"), tam=7.6)


def _bucle(ds):
    cero = [x["etiqueta"] for x in ds if x["resumen"]["segundos_T94"] == 0]
    return f"{len(ds)} pruebas, de {ds[0]['resumen']['segundos_T94']} s a 94 °C ({ds[0]['etiqueta']}) a 0 s en " + ", ".join(cero)


PRUEBAS = [  # nombre, patrón del fichero de resultados y función que da el resultado clave del último fichero
    ("Captura de datos", "prueba_captura_2*.json", lambda d: f"{d['duracion_min']:.0f} min, {d['almacenamiento']['mensajes_bus']} mensajes sin pérdidas, desviación máxima del periodo {f(max(x['desv_max'] for x in d['tags'].values() if x['desv_max'] is not None), 3)} s, CPU del gemelo {f(d['recursos'].get('cpu_gemelo_pct'), 2)} %"),
    ("Servicios del modelo con la CPU al 100 %", "prueba_servicios_2*.json", lambda d: f"{d['senales']['GD.PC1.temperature.forecast30']['n']} predicciones en {d['duracion_min']:.0f} min, periodo máximo {f(d['senales']['GD.PC1.temperature.forecast30']['periodo_max'], 2)} s"),
    ("Actuador", "prueba_actuador_2*.json", lambda d: f"escritura en {min(v['ms_escritura'] for v in d.values() if v['ok'])} a {max(v['ms_escritura'] for v in d.values() if v['ok'])} ms, {sum(1 for v in d.values() if not v['ok'])} órdenes no válidas rechazadas"),
    ("Vigilante", "prueba_vigilante_2*.json", lambda d: "vuelta al 100 % en " + " y ".join(f"{f(v['segundos_hasta_100'], 2)} s ({k.split(' (')[0]})" for k, v in d.items() if isinstance(v, dict))),
    ("Reinicio con el límite bajado", "prueba_reinicio_2*.json", lambda d: f"el vigilante restituyó el 100 % en {d['restitucion']['ms']} ms, {f(d['restitucion']['s_desde_arranque'], 1)} s después de arrancar el equipo"),
    ("Bucle cerrado bc1 a bc7", "bucle_cerrado_bc*.json", None),
    ("Experimento A/B", "ab_2*.json", lambda d: f"{d['indicadores']['segundos_T94']['fabrica']} s a 94 °C de fábrica frente a {d['indicadores']['segundos_T94']['gemelo']} s con el gemelo, pérdida del {f(d['perdida_rendimiento_pct'], 1)} %"),
    ("A/B con carga real (vídeo)", "comparacion_carga_real_2*.json", lambda d: f"{d['fabrica']['segundos_T94']} s a 94 °C de fábrica frente a {d['gemelo']['segundos_T94']} s, la misma tarea tarda un {f(d['perdida_tiempo_pct'], 1)} % más ({f(d['perdida_render_pct'], 1)} % la larga y {f(d['perdida_rafagas_pct'], 1)} % las ráfagas)"),
    ("Estrategia predictiva", "comparacion_predictivo_2*.json", lambda d: "pérdida del " + " y del ".join(f"{f(e['perdida_trabajo_pct'], 1)} % ({e['etiqueta']})" for e in d['ensayos'][1:]) + f" hasta la fase {d['hasta_fase'].split('_')[0][1:]}, 0 s a 94 °C en las dos"),
    ("Recalibración automática", "recalibracion_2*.json", lambda d: f"{d['tramos']} tramos de uso real, candidata con error en transitorios de {f(d['validacion_reciente']['candidata']['mae_transitorios'], 2)} frente a {f(d['validacion_reciente']['actual']['mae_transitorios'], 2)} °C, no se propone ({d['estado'].replace('_', ' ')})"),
    ("Recomendación y resistencia térmica", "prueba_resistencia_2*.json", lambda d: f"desvío máximo de la resistencia del {f(d['desvio_maximo'] * 100, 1)} % frente al umbral del 15 %, sin órdenes en modo recomendación"),
    ("Escenarios, diagnóstico y alertas", "prueba_servicios_ihm_2*.json", lambda d: f"escenarios en {f(min(x['s_respuesta'] for x in d['escenarios'].values()), 2)} a {f(max(x['s_respuesta'] for x in d['escenarios'].values()), 2)} s, servicio congelado detectado en {f(d['diagnostico']['s_hasta_sin_latido'], 1)} s"),
    ("Alerta de mínimo", "prueba_alerta_minimo_2*.json", lambda d: f"alerta inmediata con el límite en el mínimo en el simulador, límite real al {d['limite_real_minimo']} %"),
    ("Administrador del cuadro de mando", "prueba_admin_ihm_2*.json", lambda d: f"pausa en {f(d['s_hasta_modo_apagado'], 1)} s, PIN falso rechazado ({d['pin_incorrecto_http']}), ajuste en el control en {f(d['s_hasta_T_obj_89_en_el_control'], 2)} s"),
    ("Vigencia del modelo", "prueba_vigencia_2*.json", lambda d: f"aviso DIA-MODELO a los {f(d['s_hasta_aviso'], 0)} s con una calibración de 45 días"),
    ("Simulador", "prueba_simulador_2*.json", lambda d: f"límite real siempre al {d['limite_real_minimo']} %"),
    ("Copia y restauración", "prueba_restauracion_2*.json", lambda d: f"{d['puntos_restaurados']:,}".replace(",", ".") + f" puntos restaurados en {f(d['influx_restauracion_s'], 1)} s"),
    ("Instalación desde el paquete", "prueba_instalacion_2*.json", lambda d: f"{sum(x['ok'] for x in d['pruebas'].values())} de {len(d['pruebas'])} comprobaciones, en una instalación limpia del mismo equipo"),
    ("Pruebas automáticas", "pruebas_automaticas_2*.json", lambda d: f"{d['total'] - d['fallos']} de {d['total']} sin hardware en {f(d['segundos'], 1)} s"),
]


def resumen_pruebas(res):
    """Una fila por prueba con la fecha del último fichero, los requisitos que apoya y su resultado clave."""
    import fnmatch
    filas = []
    for nombre, patron, clave in PRUEBAS:
        fs = sorted(VER.glob(patron))
        if not fs:
            continue
        reqs = sorted(r for r, e in res.items() if any(fnmatch.fnmatch(Path(x["fichero"]).name, patron) for x in e["evidencias"]))
        m = re.search(r"_(\d{4})(\d{2})(\d{2})", fs[-1].name)
        fecha = f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else ""
        try:
            if clave is None:
                texto = _bucle([json.loads(x.read_text(encoding="utf-8")) for x in fs])
            else:
                texto = clave(json.loads(fs[-1].read_text(encoding="utf-8")))
        except (KeyError, TypeError, ValueError):
            texto = "ver anexo B"
        filas.append([nombre, fecha, ", ".join(reqs) or "apoyo a otras pruebas", texto])
    return filas

def anexo_pruebas(doc):
    """Anexo B, tablas de detalle de cada prueba (antes apartados 4.1 a 4.10)."""
    E.H(doc, "Anexo B. Detalle de las pruebas")
    E.P(doc, "Tablas de detalle de cada prueba del apartado 4, leídas de los ficheros de resultados de docs/verificacion y docs/ensayos.")
    cap = leer("docs/verificacion/prueba_captura_20261122_1429.json")
    if cap:
        E.H(doc, "B.1 Captura de datos", 2)
        rc_ = cap["recursos"]
        E.P(doc, f"Prueba de {cap['duracion_min']:.0f} min con src/verificacion/prueba_captura.py, el 22/11/2026. Se recibieron {cap['almacenamiento']['mensajes_bus']} mensajes en el bus, {cap['almacenamiento']['lineas_lago']} líneas en el lago y {cap['almacenamiento']['puntos_influx']} puntos en InfluxDB, sin pérdidas ni mensajes con formato incorrecto. El consumo medio fue del {f(rc_['cpu_total_pct'], 2)} % de la CPU y la memoria máxima de {rc_['mem_total_con_wsl_mb']:.0f} MB incluida la máquina virtual de WSL2.")
        filas = [[t, str(v["n"]), f(v["periodo_medio"], 3), f(v["periodo_max"], 3), f(v["desv_max"], 3) if v["desv_max"] is not None else "", str(v["perdidas_seq"])]
                 for t, v in sorted(cap["tags"].items())]
        E.T(doc, ["Tag", "Muestras", "Periodo medio (s)", "Periodo máx. (s)", "Desviación máx. (s)", "Pérdidas"], filas,
            [6.0, 1.8, 2.2, 2.2, 2.4, 1.8], pie=pie("Cadencia de las señales en la prueba de captura de 30 min"), tam=7.8)
    serv = ultimo("prueba_servicios_2*.json")
    if serv:
        d = json.loads(serv.read_text(encoding="utf-8"))
        E.H(doc, "B.2 Servicios de backend", 2)
        E.P(doc, f"Prueba de {d['duracion_min']:.0f} min con src/verificacion/prueba_servicios.py, realizada mientras el ensayo de caracterización del actuador cargaba la CPU al 100 %, que es la situación en que los servicios tienen menos recursos. Se mide la cadencia de las salidas del modelo y de los latidos de los servicios y la latencia desde la marca temporal de la muestra hasta la llegada del mensaje.")
        filas = [[k, str(v["n"]), f(v.get("periodo_medio"), 2), f(v.get("periodo_p99"), 2), f(v.get("periodo_max"), 2), f(v.get("latencia_media"), 2)]
                 for k, v in d["senales"].items() if v.get("n", 0) >= 3]
        E.T(doc, ["Señal o latido", "Mensajes", "Periodo medio (s)", "Percentil 99 (s)", "Periodo máx. (s)", "Latencia media (s)"], filas,
            [5.6, 1.8, 2.2, 2.2, 2.2, 2.4], pie=pie("Cadencia de las salidas del modelo y de los latidos con la CPU en carga"), tam=7.8)
    act = leer("docs/verificacion/prueba_actuador_20261124_1205.json")
    if act:
        E.H(doc, "B.3 Actuador", 2)
        E.P(doc, "Prueba con src/verificacion/prueba_actuador.py, que envía órdenes de límite con el usuario del control y mide la respuesta del conector. Desde el 24/11/2026 el conector escribe el límite con la API de energía de Windows (src/comun/potencia.py) y en las tres clases de núcleo del procesador híbrido. Con powercfg la escritura tardaba unos 230 ms en reposo y más de 5 s con la CPU saturada.")
        filas = [[k, str(v["pedido"]), "Aplicada" if v.get("ok") else "Rechazada", v.get("motivo") or "", str(v.get("ms_hasta_resultado") or ""),
                  str(v.get("ms_hasta_realimentacion") or "")] for k, v in act.items()]
        E.T(doc, ["Caso", "Pedido", "Respuesta", "Motivo", "Resultado (ms)", "Realimentación (ms)"], filas,
            [3.6, 1.5, 2.0, 4.4, 2.3, 2.6], pie=pie("Respuesta del actuador a órdenes válidas y no válidas"), tam=8)
    vig = ultimo("prueba_vigilante_*.json")
    if vig:
        d = json.loads(vig.read_text(encoding="utf-8"))
        E.H(doc, "B.4 Vigilante y vuelta a fábrica", 2)
        E.P(doc, "Prueba con src/verificacion/prueba_vigilante.py. Con el límite al 80 % se simula un fallo del control de dos formas, congelándolo (deja de emitir latido sin desconectarse) y matándolo (el bus publica su última voluntad). Se mide el tiempo desde el fallo hasta que el límite vuelve al 100 %. El vigilante corre como tarea de SYSTEM con prioridad alta y la tarea lo relanza en menos de un minuto si termina.")
        filas = [[k, f(v["segundos_hasta_100"], 2), "Sí" if v["cumple_REQ_0080"] else "No"] for k, v in d.items() if isinstance(v, dict)]
        E.T(doc, ["Fallo simulado", "Segundos hasta el 100 %", "Menos de 5 s"], filas, [7.0, 4.6, 4.8],
            pie=pie("Tiempo de vuelta a fábrica ante un fallo del control"), tam=8.6)
    bcs = sorted(VER.glob("bucle_cerrado_*.json"))
    if bcs:
        E.H(doc, "B.5 Bucle cerrado", 2)
        E.P(doc, "Prueba con src/verificacion/prueba_bucle_cerrado.py, que pone el control en modo automático, lanza 1 min de reposo, 4 min de carga del 100 % y 2 min de enfriamiento y registra cada segundo la temperatura, la predicción, el límite y el estado del control. En la primera prueba (bc1) la orden no llegó a aplicarse porque powercfg se colgó con la CPU saturada, lo que llevó a cambiar la escritura a la API de energía y a subir la prioridad del conector y del vigilante. En la segunda (bc2) el bucle funcionó, pero los límites del 90 y el 80 % no cambiaron la frecuencia y el freno térmico del firmware se produjo igual. La causa, que se identificó con la caracterización del apartado 4.6, es que solo se escribía el estado máximo de la clase 0 de núcleos.")
        filas = []
        for b in bcs:
            d = json.loads(b.read_text(encoding="utf-8"))
            s = d["resumen"]
            filas.append([d["etiqueta"], str(s["ordenes"]), f(s["limite_min"], 0), f(s["s_hasta_orden_desde_T30_88"], 2), f(s["T_max"], 0),
                          str(s["segundos_T94"]), f(s["P_media"], 1), f(s["f_media"], 0)])
        E.T(doc, ["Prueba", "Órdenes", "Límite mín. (%)", "Orden tras predicción (s)", "T máx. (°C)", "s a 94 °C o más", "P media (W)", "f media (MHz)"],
            filas, [1.6, 1.6, 2.0, 2.6, 1.8, 2.2, 2.0, 2.6], pie=pie("Pruebas de bucle cerrado con carga corta"), tam=8)
    car = sorted((DOCS / "ensayos").glob("caracterizacion_*.json"))
    if car:
        d = json.loads(car[-1].read_text(encoding="utf-8"))
        E.H(doc, "B.6 Caracterización del actuador", 2)
        E.P(doc, "Ensayo con src/ensayos/caracterizar_limite.py. Para cada límite se aplican 60 s de carga del 100 % desde reposo, que es cuando la plataforma concede el turbo, y después se mide el efecto en carga sostenida. El trabajo por segundo es el número de millones de iteraciones del generador de carga y sirve para medir el rendimiento que se pierde. Este primer ensayo se hizo escribiendo solo PROCTHROTTLEMAX y ningún límite tuvo efecto, como muestran las dos tablas siguientes.")
        filas = [[f"{k} %", f(v["limite_aplicado"], 0), f(v["f_media"], 0), f(v["P_media"], 1), f(v["T_max"], 0), str(v["s_T94"]), f(v["trabajo_por_s"], 1)]
                 for k, v in d["turbo"].items()]
        E.T(doc, ["Límite", "Aplicado (%)", "f media (MHz)", "P media (W)", "T máx. (°C)", "s a 94 °C o más", "Trabajo por s"], filas,
            [1.8, 2.2, 2.4, 2.2, 2.2, 2.6, 3.0], pie=pie("Efecto del límite durante el turbo, primeros 60 s de carga"), tam=8.4)
        filas = [[k.replace("_", " % durante ") + " s", f(v["f_media"], 0), f(v["P_media"], 1), f(v["T_media"], 1), f(v["trabajo_por_s"], 1),
                  f(v["s_hasta_cambio_frecuencia"], 0) if v["s_hasta_cambio_frecuencia"] is not None else ""] for k, v in d["meseta"].items()]
        E.T(doc, ["Tramo", "f media (MHz)", "P media (W)", "T media (°C)", "Trabajo por s", "Retardo (s)"], filas,
            [4.4, 2.4, 2.2, 2.2, 2.6, 2.6], pie=pie("Efecto del límite en carga sostenida"), tam=8.4)
    cls = DOCS / "ensayos" / "limite_clases_20261124.json"
    if cls.exists():
        d = json.loads(cls.read_text(encoding="utf-8"))
        E.P(doc, "El procesador i7-13620H es híbrido y Windows guarda un estado máximo para cada clase de núcleo. PROCTHROTTLEMAX solo afecta a la clase 0, los núcleos de eficiencia, y la clase 1, los de rendimiento, tiene su propio ajuste PROCTHROTTLEMAX1. Una prueba con 30 s de carga desde reposo lo confirma. Con solo la clase 0 al 60 % la frecuencia sigue en 3220 MHz, escriba el valor la API o powercfg. Con las dos clases al mismo valor el turbo desaparece y la frecuencia queda en el porcentaje indicado de la frecuencia base de 2400 MHz.")
        filas = [[f"Solo clase 0, {k.replace('_', ' al ')} %", f(v["f_media"], 0), f(v["P_media"], 1), f(v["T_max"], 0)] for k, v in d["solo_clase_0"].items()]
        filas += [[f"Tres clases al {k} %", f(v["f_media"], 0), f(v["P_media"], 1), f(v["T_max"], 0)] for k, v in d["tres_clases"].items()]
        E.T(doc, ["Caso", "f media (MHz)", "P media (W)", "T máx. en 30 s (°C)"], filas, [7.0, 3.0, 3.0, 3.4],
            pie=pie("Efecto del límite según las clases de núcleo que se escriben"), tam=8.4)

    ab = ultimo("ab_*.json")
    if ab:
        d = json.loads(ab.read_text(encoding="utf-8"))
        ind = d["indicadores"]
        E.H(doc, "B.7 Experimento A/B", 2)
        nombres = {"T_max": "Temperatura máxima (°C)", "segundos_T94": "Segundos a 94 °C o más (throttling)", "episodios_94": "Episodios de throttling",
                   "segundos_T90": "Segundos a 90 °C o más", "pct_bajo_objetivo": "Tiempo de carga bajo el objetivo (%)", "P_media": "Potencia media (W)",
                   "f_media": "Frecuencia media (MHz)", "rpm_media": "RPM medias del ventilador", "limite_medio": "Límite medio (%)",
                   "ordenes": "Órdenes del gemelo", "trabajo_millones_it": "Trabajo (millones de iteraciones)"}
        filas = [[n, f(ind[k]["fabrica"], 1 if isinstance(ind[k]["fabrica"], float) else 0) if ind[k]["fabrica"] is not None else "",
                  f(ind[k]["gemelo"], 1 if isinstance(ind[k]["gemelo"], float) else 0) if ind[k]["gemelo"] is not None else ""] for k, n in nombres.items() if k in ind]
        E.T(doc, ["Indicador", "Perfil de fábrica", "Gemelo"], filas, [8.4, 4.0, 4.0], pie=pie("Experimento A/B con el mismo perfil de carga"), tam=8.6)
    ihm = ultimo("prueba_servicios_ihm_*.json")
    sims = sorted(VER.glob("prueba_simulador_*.json"))
    sim = sims[-1] if sims else None
    if ihm or sim:
        E.H(doc, "B.8 Servicios de usuario y simulador", 2)
    if ihm:
        d = json.loads(ihm.read_text(encoding="utf-8"))
        E.P(doc, "Prueba con src/verificacion/prueba_servicios_ihm.py. Se piden los tres escenarios de qué pasaría si y se congela el servicio de escenarios para comprobar que el diagnóstico lo detecta y que el servicio de alertas lo publica.")
        filas = [[k, f(x.get("s_respuesta"), 2), f(x.get("T_max"), 1), "Sí" if x.get("simulado") else "No"] for k, x in d["escenarios"].items()]
        filas += [["Diagnóstico, servicio congelado detectado", f(d["diagnostico"]["s_hasta_sin_latido"], 2), "", ""],
                  ["Alerta publicada en la lista de activas", f(d["alertas"]["s_hasta_lista_activas"], 2), "", ""]]
        E.T(doc, ["Caso", "Respuesta (s)", "T máx. en 10 min (°C)", "Simulado"], filas, [7.0, 3.0, 3.6, 2.8],
            pie=pie("Escenarios, diagnóstico y alertas"), tam=8.6)
    if sim:
        todos = [json.loads(x.read_text(encoding="utf-8")) for x in sims]
        d = {"limite_real_minimo": min(x["limite_real_minimo"] for x in todos)}
        for i, x in enumerate(todos, 1):
            for k in ("A_rafaga", "B_caluroso_degradado"):
                if k in x:
                    d[f"{k} (prueba {i})"] = x[k]
        E.P(doc, f"Prueba con src/verificacion/prueba_simulador.py, que cambia al activo virtual, pone el control en automático y aplica cargas de demostración. Durante toda la prueba el límite real del procesador se mantuvo en el {d['limite_real_minimo']} % y todas las muestras llegaron marcadas como simuladas, de modo que ninguna orden del gemelo en simulación llegó al equipo.")
        filas = [[k.replace("_", " "), f(x["T_max"], 0), str(x["s_T94"]), f(x["rpm_max"], 0), f(x["limite_sim_min"], 0), f(x["ventilador_max"], 0)]
                 for k, x in d.items() if k != "limite_real_minimo"]
        E.T(doc, ["Fase", "T máx. (°C)", "s a 94 °C", "RPM máx.", "Límite mín. (%)", "Ventilador virtual (%)"], filas,
            [4.6, 2.2, 2.0, 2.2, 2.6, 2.8], pie=pie("Gemelo sobre el activo virtual"), tam=8.6)
    inst = ultimo("prueba_instalacion_2*.json")
    if inst:
        d = json.loads(inst.read_text(encoding="utf-8"))
        E.H(doc, "B.9 Instalación desde el paquete", 2)
        E.P(doc, "Prueba de REQ-0121. El paquete de src/infra/empaquetar.py (sin credenciales ni datos) se descomprimió en una carpeta nueva, se instaló con src/infra/instalar.ps1 -Perfil sim, que genera credenciales, entorno de Python, volúmenes y proyecto de Docker propios, y se comprobó con src/verificacion/prueba_instalacion.py. El alumno no dispone de otra máquina, así que la instalación se hizo en el mismo equipo con el gemelo real parado y el límite al 100 %. La prueba demuestra que el paquete basta para levantar el gemelo completo desde cero, pero no sustituye a una máquina física distinta.")
        nombres = {"paquete": "Integridad del paquete", "contenedores": "Contenedores en marcha", "bus": "Conexión al bus con credenciales nuevas",
                   "senales": "Señales del activo virtual", "modelo": "Predicción a 30 s", "latidos": "Latido de cada servicio",
                   "cuadro_de_mando": "Cuadro de mando", "escenario": "Escenario de 10 min", "bucle_baja": "Bucle cerrado, bajada del límite",
                   "bucle_restituye": "Bucle cerrado, vuelta al 100 %", "sin_ordenes_reales": "Ninguna orden al límite real",
                   "lago": "Lago de datos", "historian": "Historian"}
        import re as _re
        filas = [[nombres.get(k, k), "Cumple" if x["ok"] else "No cumple", _re.sub(r"(?<![v\d.])(\d+)\.(\d)", r"\1,\2", x["detalle"])]
                 for k, x in d["pruebas"].items()]
        E.T(doc, ["Comprobación", "Resultado", "Detalle"], filas, [4.2, 2.0, 10.2],
            pie=pie(f"Comprobaciones de la instalación desde el paquete ({inst.name})"), tam=7.8)
    aut = ultimo("pruebas_automaticas_2*.json")
    if aut:
        d = json.loads(aut.read_text(encoding="utf-8"))
        E.H(doc, "B.10 Pruebas automáticas", 2)
        E.P(doc, f"Además de las pruebas sobre el activo, el código tiene {d['total']} pruebas automáticas con pytest en la carpeta tests, que se ejecutan en {f(d['segundos'], 1)} s sin hardware, sin bus y sin Docker con src/verificacion/ejecutar_pruebas.py. Ese script deja un informe JUnit y un resumen JSON en docs/verificacion. Ninguna prueba puede tocar el procesador real, porque tests/conftest.py sustituye la escritura del límite y la API de energía por funciones que fallan si se llaman, y el bus por uno falso que solo apunta lo que se publica. Para comprobar que las pruebas detectan errores se volvió a introducir en memoria la regla antigua de escalones del 10 %, y la prueba de la primera bajada falló al recibir 90 en lugar de 99.")
        filas = [[m, x["descripcion"], str(x["pruebas"]), str(x["fallos"])] for m, x in d["modulos"].items()]
        filas.append(["Total", "", str(d["total"]), str(d["fallos"])])
        E.T(doc, ["Fichero", "Qué comprueba", "Pruebas", "Fallos"], filas, [3.2, 9.8, 1.7, 1.7],
            pie=pie(f"Pruebas automáticas por fichero ({aut.name})"), tam=8.2)


def construir(paginas=None):
    NUM[0] = 0
    E.TITULOS.clear()
    res, avisos = resolver()
    cuenta = Counter(e["resultado"] for e in res.values())
    imp = [r for r in REQS if r["prioridad"] == "Imprescindible"]
    cuenta_imp = Counter(res[r["id"]]["resultado"] for r in imp)

    doc = Document()
    E.estilo_base(doc)
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.3)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    E.cabecera_y_pie(sec, f"VER  ·  Gemelo digital térmico  ·  v{VERSION}")
    E.portada(doc, DOCS / "figuras" / "barra_termica.png", titulo="Verificación y pruebas", sigla="VER",
              lema="Matriz de verificación requisito por requisito, informe de pruebas y validación del modelo",
              version=f"{VERSION}, 2 de diciembre de 2026", paso="9 de 9, verificación, validación y sostenimiento")
    p = doc.add_paragraph()
    r = p.add_run("Control de versiones")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), E.rgb(E.NAVY)
    E.T(doc, ["Versión", "Fecha", "Cambios"],
        [["0.1", "24/11/2026", "Primera versión, con la verificación de la captura, el actuador, el vigilante y las primeras pruebas de bucle cerrado."],
         ["0.2", "24/11/2026", f"Incorpora el experimento A/B, los servicios de alertas, diagnóstico y escenarios, el simulador con ventilador virtual y el cuadro de mando. Quedan 7 requisitos en parte y 1 pendiente, que se cierran el 24 y el 26/11 hasta los 36 cumplidos."],
         ["0.3", "01/12/2026", "Revisión con la rúbrica de la asignatura. El cuerpo se reduce a 6 páginas como orienta la guía, con la matriz compacta y un resumen de las pruebas, y el detalle pasa a los anexos A (evidencias) y B (pruebas, con la instalación desde el paquete y las pruebas automáticas). REQ-0121 pasa a verificarse por prueba. El apartado 6 pasa a analizar las limitaciones que siguen abiertas aunque todos los requisitos se cumplan, con una acción, un responsable y un plazo para cada una. Se añaden la fuente de cada figura y tabla y la bibliografía. Referencias a la SRS v0.9, al SDD v0.5, a la ICD v0.5 y al documento del modelo v0.5."],
         ["0.4", "02/12/2026", "A/B con carga real (codificación de vídeo con ffmpeg) y comparación de la estrategia predictiva del control con las reglas. La limitación de la carga sintética pasa a la de las ráfagas cortas. Recalibración automática y error en el uso diario real. Referencias a la SRS v0.10, al SDD v0.6, a la ICD v0.6, al documento del modelo v0.6 y al de operación v0.3."]],
        [2.0, 2.6, 11.8])
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    r = p.add_run("Índice")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), E.rgb(E.NAVY)
    E.borde_parrafo(p._p, color=E.CIAN, sz=12, space=4)
    E.indice(doc, paginas or {})
    doc.add_page_break()

    # 1
    E.H(doc, "1. Introducción")
    E.P(doc, "El presente documento corresponde al paso 9 del método de la guía, verificación, validación y sostenimiento. Recoge la matriz de verificación de los requisitos activos, el informe de las pruebas sobre el activo real, la validación del modelo MOD-001 y las limitaciones que siguen abiertas. La fuente de la matriz es docs/verificacion/matriz.json y el generador vuelve a leer el veredicto de cada evidencia, de modo que la matriz no puede quedar desfasada respecto a las pruebas.")
    E.P(doc, f"Documentos de referencia, la guía de construcción (apartado 4.10 y tabla 7.1), la SRS v{M['documento']['srs']}, el SDD v0.6, la ICD v0.6, el documento del modelo v0.6 y el de operación v0.3. El cuerpo del documento (apartados 1 a 6) se ciñe a la extensión de 3 a 6 páginas que orienta la tabla 7.1 de la guía. El texto de cada evidencia y las tablas de detalle de cada prueba están en los anexos A y B.")
    E.cifras(doc, [(str(len(REQS)), "requisitos activos", E.NAVY), (str(cuenta["Cumple"]), "cumplen", "166534"),
                   (str(cuenta["Cumple en parte"]), "cumplen en parte", "854D0E"), (str(cuenta["Pendiente"] + cuenta["No cumple"]), "pendientes o no cumplen", E.NARANJA)])

    # 2
    E.H(doc, "2. Resumen del estado")
    abiertos = [r["id"] for r in REQS if res[r["id"]]["resultado"] != "Cumple"]
    plural = lambda n, uno, varios: f"{n} {uno if n == 1 else varios}"
    E.P(doc, f"De los {len(REQS)} requisitos activos, {plural(cuenta['Cumple'], 'se cumple', 'se cumplen')}, "
             f"{plural(cuenta['Cumple en parte'], 'se cumple en parte', 'se cumplen en parte')} y {plural(cuenta['Pendiente'] + cuenta['No cumple'], 'queda pendiente', 'quedan pendientes')}. "
             f"De los {len(imp)} imprescindibles se cumplen {cuenta_imp['Cumple']} y en parte {cuenta_imp['Cumple en parte']}. "
             + (f"Los requisitos abiertos son {', '.join(abiertos)}, y el apartado 6 indica lo que falta para cerrar cada uno." if abiertos
                else "No queda ningún requisito abierto. El apartado 6 recoge los límites que tienen algunos de esos resultados."))
    filas = []
    for c in COMP:
        rs = [r for r in REQS if r["componente"] == c]
        if rs:
            k = Counter(res[r["id"]]["resultado"] for r in rs)
            filas.append([f"**{c}**", COMP[c], str(len(rs))] + [str(k[s]) if k[s] else "" for s in ESTADOS])
    E.T(doc, ["Código", "Componente", "Total"] + ESTADOS, filas, [1.6, 5.0, 1.4, 1.8, 2.6, 2.0, 2.0],
        pie=pie("Resultado de la verificación por componente"), tam=8.6, primera_negrita=False)

    # 3
    E.H(doc, "3. Matriz de verificación")
    E.P(doc, "Una fila por requisito con el componente que lo cumple, el método y el lugar de verificación de la SRS, el resultado y los ficheros de evidencia de docs/verificacion. El texto de cada evidencia y las observaciones están en el anexo A.")
    filas = []
    for r in REQS:
        e = res[r["id"]]
        filas.append([r["id"], r["componente"], METODO[r["verificacion"]], LUGAR.get(r["lugar"], r["lugar"]), e["resultado"],
                      ", ".join(dict.fromkeys(Path(x["fichero"]).stem for x in e["evidencias"])) or "Sin evidencia todavía"])
    E.T(doc, ["Requisito", "Comp.", "Método", "Lugar", "Resultado", "Evidencia"], filas,
        [2.0, 1.2, 2.1, 2.1, 1.9, 7.1], pie=pie("Matriz de verificación"), tam=7.4)

    # 4 informe de pruebas, resumen (el detalle está en el anexo B)
    E.H(doc, "4. Informe de pruebas")
    E.P(doc, "Las pruebas sobre el activo se hicieron en el portátil PC1 con el cargador conectado y el modo de máxima eficiencia, con los scripts de src/verificacion y src/ensayos. Cada prueba deja un fichero JSON con sus medidas y su veredicto, que el generador de este documento vuelve a leer. La tabla resume cada prueba y el anexo B recoge sus tablas de detalle.")
    E.T(doc, ["Prueba", "Fecha", "Requisitos", "Resultado clave"], resumen_pruebas(res), [4.0, 1.9, 4.0, 6.5],
        pie=pie("Resumen de las pruebas"), tam=7.8)
    ab = ultimo("ab_*.json")
    if ab:
        d = json.loads(ab.read_text(encoding="utf-8"))
        ind = d["indicadores"]
        E.P(doc, f"**Experimento A/B.** Es el resultado central del gemelo (Rt en el marco formal). El mismo perfil de carga variable de unos 25 min se ejecutó dos veces seguidas con 8 min de enfriamiento entre ambas, primero con el perfil de fábrica y después con el gemelo en automático. El gemelo eliminó los {ind['segundos_T94']['fabrica']} s de freno térmico del perfil de fábrica con una pérdida de rendimiento del {f(d['perdida_rendimiento_pct'], 1)} % y sin subir las RPM medias del ventilador. La tabla completa de indicadores está en el anexo B.")
        E.cifras(doc, [(str(ind["segundos_T94"]["gemelo"]), "s a 94 °C o más con el gemelo", "166534"),
                       (str(ind["segundos_T94"]["fabrica"]), "s a 94 °C o más de fábrica", E.NARANJA),
                       (f"{f(d['perdida_rendimiento_pct'], 1)} %", "menos trabajo (máximo 20 %)", E.NAVY),
                       (f"{f(d['aumento_rpm_pct'], 1)} %", "RPM medias (máximo +15 %)", E.CIAN_OSC)])
        v = d["veredicto"]
        E.T(doc, ["Criterio", "Resultado"],
            [["REQ-0140, ningún evento de throttling con el gemelo", "Cumple" if v["REQ-0140"] else "No cumple"],
             ["REQ-0141, pérdida de rendimiento de un 20 % como mucho", "Cumple" if v["REQ-0141"] else "No cumple"],
             ["REQ-0142, temperatura bajo el objetivo el 95 % del tiempo de carga", "Cumple" if v["REQ-0142"] else "No cumple"],
             ["Criterio de éxito del borrador, RPM medias como mucho un 15 % por encima", "Cumple" if v["criterio_rpm_15"] else "No cumple"]],
            [12.0, 4.4], pie=pie("Criterios evaluados con el experimento A/B"), tam=8.4)
    cr = ultimo("comparacion_carga_real_2*.json")
    if cr:
        d = json.loads(cr.read_text(encoding="utf-8"))
        E.P(doc, f"**Carga real.** El 02/12 se repitió la comparación con una aplicación real, una codificación de vídeo de tamaño fijo con ffmpeg (una larga, como un renderizado, y seis ráfagas cortas, como compilar y probar). De fábrica hubo {d['fabrica']['segundos_T94']} s de freno en {d['fabrica']['episodios_94']} episodios, porque cada ráfaga llevaba el chip a 93-94 °C con el turbo. Con el gemelo, ninguno y un máximo de {f(d['gemelo']['T_max'], 0)} °C. La misma tarea tardó un {f(d['perdida_tiempo_pct'], 1)} % más, un {f(d['perdida_render_pct'], 1)} % en la codificación larga y un {f(d['perdida_rafagas_pct'], 1)} % en las ráfagas, que es donde el turbo más rinde y donde el gemelo lo quita para no llegar al freno.")
    cp = ultimo("comparacion_predictivo_2*.json")
    if cp:
        d = json.loads(cp.read_text(encoding="utf-8"))
        e = {x["etiqueta"]: x for x in d["ensayos"]}
        E.P(doc, f"**Estrategia predictiva.** Con el mismo perfil del A/B, la estrategia predictiva (D-25) se comparó hasta la fase 37 de 40, porque el ensayo se cortó al desconectar el cargador. Ninguna estrategia llegó al freno y las dos usaron solo el 100 y el 99 %, con el mismo límite medio, y perdieron un {f(e['abC']['perdida_trabajo_pct'], 1)} % (predictiva) y un {f(e['abB4']['perdida_trabajo_pct'], 1)} % (reglas) de trabajo, diferencia que cabe en el cambio de condiciones entre días. En este equipo el único escalón con efecto es quitar el turbo y la regla simple ya es tan buena como el modelo, así que el control sigue por reglas.")

    # 5 validación del modelo
    E.H(doc, "5. Validación del modelo")
    val, tm, tp, tl, gana = validacion_modelo()
    E.P(doc, f"El modelo MOD-001 se calibró con el ensayo por escalones y se validó con conjuntos de datos no usados en la calibración. La métrica de REQ-0021 es el error absoluto medio de la predicción a 30 s en los transitorios, los instantes en que la temperatura cambia 3 °C o más en 30 s sin que la carga cambie en ese horizonte. En el conjunto de validación el error es de {f(tm, 2)} °C, un {(1 - tm / tp) * 100:.0f} % menor que el de la persistencia. El detalle está en el documento del modelo.")
    filas = [[k, str(v["n_transitorios"]), f(v["mae_modelo_transitorios"], 2), f(v["mae_persistencia_transitorios"], 2), f(v["mae_lineal_transitorios"], 2),
              "Mejora" if v["mae_modelo_transitorios"] < min(v["mae_persistencia_transitorios"], v["mae_lineal_transitorios"]) else "No mejora"]
             for k, v in val.items()]
    E.T(doc, ["Conjunto", "Transitorios", "Modelo (°C)", "Persistencia (°C)", "Lineal (°C)", "Frente a las ingenuas"], filas,
        [4.6, 2.0, 2.2, 2.6, 2.2, 2.8], pie=pie("Error a 30 s en transitorios por conjunto de validación"), tam=8.4)

    # 6 limitaciones (rúbrica A8, análisis honesto aunque todos cumplan)
    E.H(doc, "6. Limitaciones y acciones propuestas")
    pend = [r for r in REQS if res[r["id"]]["resultado"] != "Cumple"]
    if pend:
        E.P(doc, "Quedan abiertos los requisitos siguientes, con lo que falta para cerrarlos.")
        E.B(doc, [f"**{r['id']}** ({res[r['id']]['resultado'].lower()}). {res[r['id']].get('observaciones', 'Sin observaciones.')}" for r in pend])
    else:
        E.P(doc, "Todos los requisitos activos se cumplen, pero varios resultados tienen límites que conviene declarar. La tabla recoge cada uno, su efecto, la acción propuesta, quién la lleva y cuándo. El responsable es el administrador del gemelo, hoy el alumno, salvo que se indique otra cosa.")
    E.T(doc, ["Limitación", "Efecto", "Acción propuesta", "Plazo"],
        [["La instalación desde el paquete se ha probado en una carpeta y un proyecto de Docker aparte del mismo equipo (apartado 4.9), no en otra máquina física", "La guía pide un despliegue reproducible en otra máquina. Queda demostrado que el paquete basta, pero no que funcione en otro hardware ni con otra instalación de Docker", "Repetir empaquetar.py, instalar.ps1 -Perfil sim y prueba_instalacion.py en un PC prestado con Docker Desktop (paquete de 0,8 MB, unos 30 min) y añadir el resultado", "Cuando haya otro equipo"],
         ["REQ-0110 se cumple con poco margen (CPU total del 3,0 al 3,2 % frente al 4 %, memoria de 1,66 a 1,88 GB frente a 2 GB)", "Una actualización de Docker Desktop o de WSL2 podría superar el límite", "Repetir prueba_captura.py tras cada actualización de la plataforma (plan de sostenimiento)", "Tras cada actualización"],
         ["Con carga real la pérdida es del 11,7 %, pero en ráfagas cortas llega al 27 %, porque el gemelo quita el turbo en cargas que de fábrica se quedan en el borde del freno (93-94 °C)", "Las tareas cortas y repetidas son las que más notan el gemelo", "Probar un objetivo algo más alto o un margen que dependa de la duración prevista de la carga, y repetir el A/B con carga real", "Siguiente vuelta"],
         ["El mantenimiento predictivo tiene 3 medidas de la resistencia térmica en 3 días", "Todavía no hay tendencia ni fecha estimada de limpieza (REQ-0060 se verifica con el desvío, no con la tendencia)", "Dejar el gemelo en uso diario y revisar el estado de la refrigeración cada mes", "Un mes de uso"],
         ["Solo se ha ensayado el modo de máxima eficiencia de Lenovo (TBD-01)", "En un modo de más potencia el turbo y el freno pueden cambiar y el modelo no está validado", "Ensayo por escalones y A/B en el modo de más potencia si se consigue activarlo", "Siguiente vuelta"],
         ["El límite mínimo (60 %) y la deriva del 15 % siguen con valores de simulación (TBD-02 y TBD-07)", "Pueden ser más estrictos o más laxos de lo necesario", "Ensayos de usabilidad y datos de uso diario", "Un mes de uso"],
         ["La gráfica integrada comparte encapsulado con la CPU y el cuadro de mando en modo completo añade hasta 12 W", "En bc5 el chip tocó el freno 4 s con el cuadro de mando abierto", "Usar el modo ligero en pruebas y demostraciones. MOD-001 v1.2 ya descuenta la potencia de la gráfica", "Hecho, vigilar"],
         ["En el uso diario real de la semana del 25/11 al 02/12 el error a 30 s en transitorios es de 3,9 °C, frente a 5,0 de la persistencia", "Mejora a la persistencia, pero queda por encima de los 3 °C de REQ-0021, que se verifica con ensayos. El uso diario incluye la gráfica integrada, cambios de límite del propio gemelo y cargas que nadie puede prever", "Separar en la métrica en vivo los instantes con cambio de límite y seguir la cifra con la recalibración semanal", "Siguiente vuelta"],
         ["Con un cambio de límite en el horizonte la predicción no se cumple por diseño (unos 11,7 °C de error)", "El error en vivo del modelo no se puede comparar con el de validación en esos instantes", "La métrica en vivo (GD.PC1.model.mae30) excluye los cambios de carga, conviene excluir también los cambios de límite", "Siguiente vuelta"]],
        [4.6, 4.2, 5.4, 2.2], pie=pie("Limitaciones abiertas y acciones propuestas"), tam=7.8)
    E.bibliografia(doc, ["guia", "ieee1012", "iso29148", "hyndman"], "7. Bibliografía")
    anexo_evidencias(doc, res)
    anexo_pruebas(doc)
    doc.save(OUT)
    # resultado resuelto, para la presentación y otros generadores
    (VER / "matriz_resultado.json").write_text(json.dumps({
        "cuenta": {**{k: cuenta.get(k, 0) for k in ESTADOS}, "total": len(REQS)},
        "requisitos": {k: {"resultado": v["resultado"], "observaciones": v.get("observaciones", ""), "evidencias": v.get("evidencias", [])} for k, v in res.items()}},
        ensure_ascii=False, indent=1), encoding="utf-8")
    return avisos


if __name__ == "__main__":
    construir()
    E.TITULOS_PREVIOS[:] = [t for t in E.TITULOS if t[0] <= 2]
    construir({t: "00" for _, t in E.TITULOS})
    pag = E.paginas_de_titulos(OUT)
    avisos = construir(pag)
    print("avisos", avisos or "ninguno")
    print("Titulos sin pagina", [t for _, t in E.TITULOS if t not in pag])
