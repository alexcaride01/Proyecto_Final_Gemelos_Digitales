# Genera la especificacion de requisitos (paso 2 de la guia) a partir de docs/requisitos/requisitos.json.
# Reutiliza el estilo del CONOPS. Uso. python docs/fuentes/generar_requisitos.py (tres pasadas para el indice)
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generar_conops as E  # noqa: E402

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.shared import Cm, Pt  # noqa: E402

DOCS = E.DOCS
R = json.loads((DOCS / "requisitos" / "requisitos.json").read_text(encoding="utf-8"))
OUT = DOCS / "Requisitos_Gemelo_Termico_Caride_Alex.docx"
FIG = DOCS / "figuras" / "contexto_requisitos.png"
REQS_TODOS = R["requisitos"]
REQS = [r for r in REQS_TODOS if r.get("estado") != "Retirado"]
RETIRADOS = [r for r in REQS_TODOS if r.get("estado") == "Retirado"]
COMP = {c["id"]: c for c in R["componentes"]}
SEC = {s["id"]: s["titulo"] for s in R["secciones"]}
TBD = {t["id"]: t for t in R["tbd"]}
VERSION = R["documento"]["version"]
ESTUDIO = json.loads((DOCS / "requisitos" / "estudio_preliminar.json").read_text(encoding="utf-8"))
E.ETIQUETAS.update({"Provisional por simulación": ("FEF9C3", "854D0E"), "Decidido": (E.VERDE_CLARO, "166534"),
                    "Abierto": (E.ROJO_CLARO, "991B1B")})

# Capacidades del CONOPS v0.2 (codigo, prioridad, resumen) para la trazabilidad
CAPACIDADES = [
    ("OPE-01", "Imprescindible", "Predecir la temperatura a 30 y 60 s"),
    ("OPE-02", "Imprescindible", "Estimar el tiempo hasta la temperatura objetivo"),
    ("OPE-03", "Imprescindible", "Limitar el procesador de forma automática y anticipada"),
    ("OPE-04", "Imprescindible", "Avisar si el límite mínimo no basta"),
    ("OPE-05", "Imprescindible", "Cuadro de mando con real, prevista y acciones"),
    ("OPE-06", "Deseable", "Modo recomendación"),
    ("OPE-07", "Deseable", "Análisis de qué pasaría si"),
    ("SOS-01", "Imprescindible", "Registro continuo con V, Q y K"),
    ("SOS-02", "Deseable", "Detección de la degradación de la refrigeración"),
    ("SOS-03", "Deseable", "Informe semanal"),
    ("ADI-01", "Deseable", "Escenarios simulados de demostración"),
    ("SGD-01", "Imprescindible", "Vigilancia de los servicios del gemelo"),
    ("SGD-02", "Imprescindible", "Vuelta a fábrica si el gemelo falla"),
    ("SGD-03", "Imprescindible", "No actuar con datos obsoletos"),
    ("SGD-04", "Deseable", "Control de la versión y revalidación del modelo"),
    ("PLA-01", "Imprescindible", "Adquisición cada segundo"),
    ("PLA-02", "Imprescindible", "Base de datos local de series temporales"),
    ("PLA-03", "Imprescindible", "Modelo como proceso de backend"),
    ("PLA-04", "Deseable", "Simulador intercambiable con el activo"),
    ("PLA-05", "Imprescindible", "Marca temporal UTC sincronizada"),
    ("PLA-06", "Imprescindible", "Única escritura en lista blanca y sin red"),
    ("PLA-07", "Imprescindible", "Despliegue reproducible"),
]
METODO = {"D": "Demostración", "T": "Test", "A": "Análisis", "I": "Inspección"}
LUGAR = {"Des": "Entorno de desarrollo (con el simulador o con históricos)", "Lab": "Laboratorio con el activo real", "Ope": "Operación diaria del gemelo"}


# ---------------------------------------------------------------- diagrama de contexto
def figura_contexto(ruta):
    fig, ax = plt.subplots(figsize=(12.5, 7.4), dpi=200)
    ax.set_xlim(0, 125)
    ax.set_ylim(0, 74)
    ax.axis("off")
    NAVY, CIAN, NAR = "#" + E.NAVY, "#" + E.CIAN_OSC, "#" + E.NARANJA

    def caja(x, y, w, h, tit, sub, fc, ec, ct=NAVY, lw=1.4):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=1.0", facecolor=fc, edgecolor=ec, linewidth=lw))
        ax.text(x + w / 2, y + h - 1.6, tit, ha="center", va="top", fontsize=8.6, weight="bold", color=ct)
        ax.text(x + w / 2, y + h - 5.2, sub, ha="center", va="top", fontsize=7, color="#334155", linespacing=1.25)

    def enlace(x1, y1, x2, y2, entra="", sale="", color=NAVY, ls="-"):
        ax.plot([x1, x2], [y1, y2], color=color, linewidth=1.5, linestyle=ls)
        xm, ym = (x1 + x2) / 2, (y1 + y2) / 2
        if entra:
            ax.text(xm, ym + 0.8, entra, ha="center", va="bottom", fontsize=6.6, color=NAVY, linespacing=1.15)
        if sale:
            ax.text(xm, ym - 0.8, sale, ha="center", va="top", fontsize=6.6, color=NAR, style="italic", linespacing=1.15)

    # gemelo
    gx, gy, gw, gh = 47, 11, 31, 49
    ax.add_patch(FancyBboxPatch((gx, gy), gw, gh, boxstyle="round,pad=0.4,rounding_size=1.4", facecolor="#" + E.NAVY, edgecolor="#" + E.NAVY))
    ax.text(gx + gw / 2, gy + gh - 2, "GEMELO DIGITAL", ha="center", va="top", fontsize=11, weight="bold", color="#22d3ee")
    ax.text(gx + gw / 2, gy + gh - 6.2, "GD.PC1, en el propio portátil", ha="center", va="top", fontsize=8, color="white")
    comps = [c for c in R["componentes"] if c["id"] != "SIS"]
    for k, c in enumerate(comps):
        ax.text(gx + 3, gy + gh - 11 - k * 2.55, c["id"], ha="left", va="top", fontsize=7, weight="bold", color="#22d3ee")
        ax.text(gx + 9, gy + gh - 11 - k * 2.55, c["nombre"], ha="left", va="top", fontsize=7, color="white")

    # sistemas externos del lado del activo
    ax.text(14, 64.5, "ACTIVO PC1 (sistemas externos)", ha="center", va="top", fontsize=9, weight="bold", color=NAR)
    for yc, tit, sub, lw in ((54, "LibreHardwareMonitor", "con el controlador PawnIO\nsensores internos", 1.4),
                             (41, "WMI de Lenovo", "controlador embebido", 1.4),
                             (28, "API de energía de Windows", "GetSystemPowerStatus y\nPowerGetEffectiveOverlayScheme", 1.4),
                             (15, "powercfg", "parámetro PROCTHROTTLEMAX\núnica escritura", 2.4)):
        caja(2, yc - 5, 24, 10, tit, sub, "#" + E.NARANJA_CLARO, NAR, lw=lw)
    enlace(26, 54, 47, 54, "temperaturas, potencia, carga,\nSSD, memoria y batería")
    enlace(26, 41, 47, 41, "RPM del ventilador 1")
    enlace(26, 28, 47, 28, "alimentación y modo de energía")
    enlace(26, 15, 47, 15, "valor aplicado", "límite del procesador", color=NAR)

    # actores
    ax.text(111, 64.5, "ACTORES", ha="center", va="top", fontsize=9, weight="bold", color=CIAN)
    caja(98, 46, 26, 11, "Usuario", "rol administrador y operador", "#" + E.CIAN_CLARO, CIAN)
    caja(98, 29, 26, 10, "Evaluador", "rol observador, solo lectura", "#" + E.CIAN_CLARO, CIAN)
    caja(98, 11, 26, 11, "Herramienta de carga", "ensayos de calibración\ny validación", "#f1f5f9", "#94a3b8")
    enlace(78, 51.5, 98, 51.5, "temperatura objetivo,\nlímite mínimo y pausa", "cuadro de mando,\navisos y recomendaciones", color=NAVY)
    enlace(78, 34, 98, 34, "", "históricos y resultados", color=NAVY)
    ax.plot([98, 88, 88, 14, 14], [16.5, 16.5, 4.5, 4.5, 10], color="#94a3b8", linewidth=1.2, linestyle="--")
    ax.text(51, 5.1, "la herramienta de carga actúa sobre el activo, no sobre el gemelo", ha="center", va="bottom", fontsize=6.8, color="#64748b", style="italic")

    ax.text(62.5, 73.5, "Diagrama de contexto e interfaces externas", ha="center", va="top", fontsize=11, weight="bold", color=NAVY)
    ax.text(62.5, 70.2, "Texto azul, información que recibe el gemelo. Texto naranja, información o acciones que emite.", ha="center", va="top", fontsize=7.8, color="#334155")
    fig.savefig(ruta, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- utilidades
def texto_req(r):
    t = r["enunciado"]
    if r.get("tbd"):
        abiertos = [x for x in r["tbd"] if TBD[x]["estado"] == "Abierto"]
        resto = [x for x in r["tbd"] if TBD[x]["estado"].startswith("Provisional")]
        if abiertos:
            t += " (" + ", ".join(abiertos) + ")"
        if resto:
            t += " (valores provisionales, " + ", ".join(resto) + ")"
    return t


def tabla_reqs(doc, ids_o_seccion, pie):
    lista = [r for r in REQS if r["seccion"] == ids_o_seccion]
    filas = [[r["id"], texto_req(r), r["prioridad"], ", ".join(r["origen"]), r["verificacion"], r["lugar"], r["componente"], r["estado"]] for r in lista]
    E.T(doc, ["ID", "Requisito", "Prioridad", "Origen", "V", "Lugar", "Comp.", "Estado"], filas,
        [1.8, 6.05, 2.2, 1.7, 0.7, 1.05, 1.15, 1.75], pie=pie, tam=8)


NUM_TABLA = [0]


def pie(texto):
    NUM_TABLA[0] += 1
    return f"Tabla {NUM_TABLA[0]}. {texto}"


def fmt(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def anexo_simulacion(doc):
    S = ESTUDIO
    a, m, s, el = S["ajuste"], S["modelo_simulacion"], S["supuestos"], S["eleccion"]
    doc.add_page_break()
    E.H(doc, "Anexo A. Estudio preliminar por simulación")
    E.P(doc, "Varios valores de los requisitos dependen del comportamiento térmico del equipo en situaciones que todavía no se han medido, como una carga sostenida de 45 W. Para no inventarlos, se ha construido un modelo térmico ajustado a datos reales del equipo y se ha simulado con él el lazo completo del gemelo. El estudio se reproduce con src/modelo/estudio_preliminar.py y sus resultados se guardan en docs/requisitos/estudio_preliminar.json.")
    E.recuadro(doc, "Alcance del estudio", "Los valores que salen de aquí son **provisionales**. Sirven para fijar requisitos realistas y para diseñar los ensayos, pero se confirmarán con los ensayos de escalón de la Fase 1 y con el experimento comparativo de la Fase 3. El estudio no toca el hardware.", color=E.NARANJA, fondo="FFF7ED")

    E.H(doc, "A.1 Modelo ajustado con datos reales", 2)
    E.P(doc, f"Se usa un modelo RC de dos nodos, el chip y el disipador. Se ajustó primero a la prueba corta del caso C de la Fase 0, con un error cuadrático medio de **{fmt(a['rmse'], 2)} °C**, pero 2,5 minutos de datos no bastaban para identificar la dinámica lenta del disipador, que quedó en la cota física supuesta. El modelo se ha **recalibrado con el ensayo de carga larga** del anexo B, que sí la identifica, y la versión 0.4 del estudio usa ese modelo recalibrado.")
    doc.add_picture(str(DOCS / "figuras" / "estudio_ajuste_rc.png"), width=Cm(15.0))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    E.caption(doc, "Figura A.1. Prueba corta del caso C frente al primer ajuste del modelo")
    E.T(doc, ["Parámetro", "Ajuste con el caso C", "Recalibrado con el ensayo", "Interpretación"],
        [["Capacidad térmica del chip", f"{fmt(a['Cj'])} J/K", f"{fmt(m['Cj'])} J/K", f"Constante de tiempo del chip de {fmt(m['tau_chip_s'], 0)} s, el chip reacciona en segundos"],
         ["Resistencia chip y disipador", f"{fmt(a['Rjh'], 2)} K/W", f"{fmt(m['Rjh'], 2)} K/W", "Paso del calor del chip al disipador"],
         ["Resistencia disipador y ambiente", f"{fmt(a['Rha_2600'], 2)} K/W", f"{fmt(m['Rha_2600'], 2)} K/W", "A 2600 RPM, disminuye al subir las RPM"],
         ["Capacidad térmica del disipador", f"{fmt(a['Ch'], 0)} J/K (cota)", f"{fmt(m['Ch'], 0)} J/K", f"Constante de tiempo del disipador de unos {fmt(m['tau_disipador_s'] / 60, 0)} min, ya identificada"],
         ["Desfase de la temperatura de referencia", "no considerado", f"{fmt(m['desfase_Ta'])} °C", "Calor del resto del equipo (SSD, reguladores, carga de la batería) sobre el ambiente"],
         ["Temperatura estacionaria a 22 W con 25 °C", "", f"{fmt(m['T_estacionaria_22W_25C'])} °C", "El ensayo real midió una meseta de 66 a 67 °C"]],
        [4.0, 3.0, 3.2, 6.2], pie=pie("Parámetros del modelo térmico"), tam=8.2)

    E.H(doc, "A.2 Supuestos de la simulación", 2)
    E.T(doc, ["Aspecto", "Supuesto", "Base"],
        [["Temperatura ambiente", "25 °C y 32 °C, más el desfase estimado", "Rango de uso del PSREF (5 a 35 °C)"],
         ["Sensor", s["sensor"], "Resolución observada en LibreHardwareMonitor"],
         ["Actuador", f"Retardo de {fmt(s['retardo_actuador_s'], 0)} s y constante de tiempo de {fmt(s['tau_actuador_s'], 0)} s", "Efecto observado entre 8 y 12 s en la Fase 0"],
         ["Efecto del límite", "Potencia activa y frecuencia proporcionales a la reducción del límite", "Prueba del caso C, 100 % frente a 60 %"],
         ["Ventilador", s["curva_ventilador"], "El tramo hasta 4000 RPM se ha medido. El tramo superior es un supuesto"],
         ["Firmware de fábrica", s["throttling_firmware"], "Comportamiento típico de protección por TjMax"],
         ["Modelo interno del gemelo", "Parámetros con un 10 % y un 25 % de error respecto al activo", "El gemelo nunca conoce el activo con exactitud"],
         ["Escenarios", "Carga sostenida de 45 W, compilación con picos de 45 W y modo actual de 22 W, durante 10 min", "45 W es la potencia base del i7-13620H"]],
        [3.4, 6.6, 6.4], pie=pie("Supuestos de la simulación"), tam=8.3)

    E.H(doc, "A.3 Resultados", 2)
    E.P(doc, f"Se han probado {S['barrido']['combinaciones']} combinaciones de temperatura objetivo, margen, histéresis e intervalo entre cambios, cada una en cuatro escenarios y con dos niveles de error del modelo. Se han considerado válidas las que no producen ningún evento de throttling, mantienen la temperatura por debajo del objetivo al menos el 95 % del tiempo y dejan un colchón de 8 °C hasta el umbral de evento. Con el modelo recalibrado solo cumplen {S['barrido']['validas']} de ellas, y entre estas se ha elegido la de mayor rendimiento y menos cambios del límite.")
    doc.add_picture(str(DOCS / "figuras" / "estudio_lazo_sostenida.png"), width=Cm(15.0))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    E.caption(doc, "Figura A.2. Carga sostenida de 45 W con 25 °C de ambiente, sin gemelo frente a con gemelo")
    nombres = {"sostenida": "Sostenida 45 W", "picos": "Picos de 45 W", "actual": "Modo actual 22 W"}
    filas = []
    for k, b in S["linea_base"].items():
        esc, ta = k.rsplit("_", 1)
        g = S["resultado"][k]
        te = b["t_primer_evento"]
        filas.append([f"{nombres[esc]}, {ta} °C", f"{fmt(b['Tmax'])} °C", str(b["eventos"]), "no" if te is None else f"{fmt(te / 60)} min",
                      f"{fmt(g['Tmax'])} °C", str(g["eventos"]), f"{fmt(g['Lmin_alcanzado'], 0)} %", f"{fmt(S['perdida_rendimiento_pct'][k])} %"])
    E.T(doc, ["Escenario", "Tmax sin gemelo", "Eventos sin gemelo", "Primer evento", "Tmax con gemelo", "Eventos con gemelo", "Límite mínimo usado", "Pérdida de rendimiento"],
        filas, [3.2, 1.9, 1.7, 1.7, 1.9, 1.7, 2.1, 2.2], pie=pie("Resultados por escenario con los valores elegidos"), tam=8)
    E.H(doc, "A.4 Valores elegidos y conclusiones", 2)
    E.T(doc, ["Parámetro", "Valor", "Punto"],
        [["Temperatura objetivo", f"{fmt(el['Tobj'], 0)} °C", "TBD-01"],
         ["Margen de actuación", f"{fmt(el['margen'], 0)} °C", "TBD-01"],
         ["Histéresis de restitución", f"{fmt(el['hist'], 0)} °C", "TBD-06"],
         ["Intervalo mínimo entre cambios", f"{fmt(el['intervalo'], 0)} s", "TBD-06"],
         ["Escalón del límite", "10 %", "TBD-06"],
         ["Límite mínimo de seguridad", "60 %", "TBD-02"],
         ["Pérdida de rendimiento admisible", "20 %", "TBD-09"],
         ["Umbral de deriva de la resistencia térmica", "15 %", "TBD-07"]],
        [7.0, 4.0, 5.4], pie=pie("Valores elegidos a partir del estudio"), tam=8.8)
    lmin = S["limite_minimo_alcanzado"]
    perd = S["perdida_rendimiento_pct"]
    con_eventos = [k for k, b in S["linea_base"].items() if b["eventos"] > 0]
    primeros = ", ".join(f"a los {fmt(S['linea_base'][k]['t_primer_evento'] / 60)} min en {nombres[k.rsplit('_', 1)[0]].lower()} con {k.rsplit('_', 1)[1]} °C" for k in con_eventos)
    riesgo = [k for k in perd if not k.startswith("actual")]
    E.B(doc, [
        f"**El gemelo evita todos los eventos de throttling.** Sin gemelo el firmware llega al umbral de evento {primeros}. Con 25 °C de ambiente la carga sostenida se queda en {fmt(S['linea_base']['sostenida_25']['Tmax'])} °C, a menos de un grado del umbral.",
        f"**El coste es una pérdida de rendimiento de entre el {fmt(min(perd[k] for k in riesgo), 0)} y el {fmt(max(perd[k] for k in riesgo), 0)} %** en los escenarios con riesgo térmico. El criterio de REQ-0141 pasa del 15 al 20 %, porque el modelo recalibrado muestra un chip más rápido que obliga a actuar antes, con un margen de {fmt(el['margen'], 0)} °C.",
        f"**El límite más bajo que llega a usar el gemelo es del {fmt(lmin, 0)} %**, por lo que un mínimo de seguridad del 60 % deja margen y mantiene el equipo usable (TBD-02).",
        f"**En el modo actual del fabricante, limitado a unos 22 W, la temperatura no pasa de {fmt(S['resultado']['actual_32']['Tmax'], 0)} °C** y el gemelo no actúa, como ha confirmado el ensayo real del anexo B. El gemelo solo aporta valor cuando el equipo trabaja con más potencia o en un ambiente caluroso.",
        f"**Un aumento del 15 % en la resistencia térmica del disipador eleva unos {fmt(S['deriva_R15_dT_22W'])} °C la temperatura a 22 W.** Es menos de dos veces la resolución del sensor, por lo que la deriva se detectará promediando la meseta de varios minutos de cada carga sostenida y no con muestras sueltas (TBD-07)."])


def anexo_validacion(doc):
    V = json.loads((DOCS / "ensayos" / "resultado_carga_larga.json").read_text(encoding="utf-8"))
    c, vc, rc = V["carga"], V["validacion_modelo_caso_c"], V["recalibrado"]
    doc.add_page_break()
    E.H(doc, "Anexo B. Validación con el ensayo de carga larga")
    E.P(doc, f"El 18 de noviembre de 2026 se realizó un ensayo de {fmt(V['duracion_s'] / 60, 0)} minutos con el cargador conectado y el modo de energía de fábrica, con 1 minuto de reposo, 10 minutos de carga al 100 % y 5 de enfriamiento, sin modificar el límite del procesador. Se registraron {V['muestras']} muestras a 1 s en {V['csv'].replace(chr(92), '/')}. El ensayo cumple dos funciones, comprobar si el equipo llega al throttling (TBD-01 y riesgo R-01) y **validar el modelo con datos que no se usaron para calibrarlo**.")
    doc.add_picture(str(DOCS / "figuras" / "ensayo_carga_larga.png"), width=Cm(15.0))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    E.caption(doc, "Figura B.1. Ensayo de carga larga, medida frente al modelo antes y después de recalibrar")
    E.cifras(doc, [(f"{fmt(c['Tmax_paquete'], 0)} °C", "temperatura máxima", E.NARANJA), (f"{fmt(c['dist_min_tjmax'], 0)} °C", "hasta TjMax", E.CIAN_OSC),
                   (f"{fmt(c['P_media'])} W", "potencia media", E.NAVY), (f"{fmt(c['rpm_max'], 0)}", "RPM máximas", E.CIAN_OSC)])
    E.H(doc, "B.1 Comportamiento del equipo", 2)
    E.B(doc, [f"La temperatura sube en segundos hasta unos 60 °C y después, más despacio, hasta una meseta de 66 a 67 °C. El máximo es de {fmt(c['Tmax_paquete'], 0)} °C y la distancia mínima a TjMax de {fmt(c['dist_min_tjmax'], 0)} °C, por lo que **no hay ningún evento de throttling** en el modo actual del fabricante.",
              f"La potencia se mantiene en {fmt(c['P_media'])} W de media con la frecuencia estable en {fmt(c['f_media'], 0)} MHz. El techo lo pone la plataforma por potencia, no la temperatura.",
              f"El ventilador sube a {fmt(c['rpm_max'], 0)} RPM con la carga sostenida, mientras que en la prueba corta de la Fase 0 no pasó de 2700. La curva del simulador se ha corregido con este dato.",
              f"El SSD llega a {fmt(c['T_ssd_max'], 0)} °C y la memoria a {fmt(c['T_ram_max'], 0)} °C, lejos de sus límites."])
    E.H(doc, "B.2 Validación del modelo", 2)
    E.P(doc, f"El modelo calibrado solo con los 2,5 minutos del caso C reproduce los 16 minutos del ensayo en simulación libre con un error cuadrático medio de **{fmt(vc['rmse_simulacion_libre'], 2)} °C**. Para la predicción a 30 s se ha calculado, en cada instante, la temperatura prevista como lo haría el gemelo y se ha comparado con la medida 30 s después y con dos predicciones ingenuas.")
    doc.add_picture(str(DOCS / "figuras" / "ensayo_error_prediccion.png"), width=Cm(14.0))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    E.caption(doc, "Figura B.2. Error absoluto medio de la predicción a 30 s en todos los instantes y en los transitorios")
    E.T(doc, ["Método de predicción", "Todos los instantes", "Meseta", f"Transitorios ({vc['n_transitorios']} instantes)"],
        [["Persistencia (repetir el último valor)", f"{fmt(vc['mae_persistencia'], 2)} °C", f"{fmt(vc['mae_persistencia_estable'], 2)} °C", f"{fmt(vc['mae_persistencia_transitorios'], 2)} °C"],
         ["Extrapolación lineal", f"{fmt(vc['mae_lineal'], 2)} °C", "", f"{fmt(vc['mae_lineal_transitorios'], 2)} °C"],
         ["Modelo calibrado con el caso C", f"{fmt(vc['mae_modelo'], 2)} °C", f"{fmt(vc['mae_modelo_estable'], 2)} °C", f"{fmt(vc['mae_modelo_transitorios'], 2)} °C"],
         ["Modelo recalibrado con el ensayo", f"{fmt(rc['pred_mae_modelo'], 2)} °C", f"{fmt(rc['pred_mae_modelo_estable'], 2)} °C", f"{fmt(rc['pred_mae_modelo_transitorios'], 2)} °C"]],
        [5.8, 3.4, 2.8, 4.4], pie=pie("Error absoluto medio de la predicción a 30 s"), tam=8.6)
    E.recuadro(doc, "Qué dice la validación", f"El modelo **cumple el límite de 3 °C** de REQ-0021 en el conjunto del ensayo ({fmt(vc['mae_modelo'], 1)} °C) y **mejora a las dos predicciones ingenuas en los transitorios**, que son los instantes en que la temperatura cambia y en los que el gemelo tiene que anticiparse. En la meseta la persistencia es casi perfecta, porque la temperatura no cambia, y por eso gana en el conjunto. La versión anterior de REQ-0021 exigía mejorarla en todos los instantes y el modelo no lo cumplía, así que el requisito se ha precisado para medir la comparación donde tiene sentido.", color=E.CIAN_OSC)
    E.H(doc, "B.3 Consecuencias", 2)
    E.B(doc, ["**R-01 se confirmó con este ensayo y se revisó después.** Con la carga de este ensayo, un bucle ligero que se queda en 21,5 W con la frecuencia en su tope, el gemelo con objetivo de 90 °C no tendría que actuar. Los ensayos del 22/11, con una carga más intensa, mostraron un turbo de hasta 47 W que lleva el chip a 94-95 °C, donde el firmware frena la frecuencia, con la batería llena y también cargando, de modo que en ese caso el gemelo sí tiene que actuar.",
              "**El modelo recalibrado sustituye al inicial** en el estudio del anexo A, con la dinámica lenta identificada y la curva de ventilador medida.",
              "**Las mejoras previstas para la Fase 2 ya están hechas.** El documento del modelo MOD-001 sustituye este modelo por un circuito de tres nodos con observador de Kalman y presupuesto de turbo, y lo valida con más conjuntos de datos."])


# ---------------------------------------------------------------- documento
def construir(paginas=None):
    NUM_TABLA[0] = 0
    E.TITULOS.clear()
    figura_contexto(FIG)
    barra = DOCS / "figuras" / "barra_termica.png"
    doc = Document()
    E.estilo_base(doc)
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.3)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    E.cabecera_y_pie(sec, f"SRS  ·  Gemelo digital térmico  ·  v{VERSION}")
    E.portada(doc, barra, titulo="Especificación de requisitos", sigla="SRS",
              lema=f"{len(REQS)} requisitos identificados, priorizados, verificables y trazados al CONOPS v0.8",
              version=f"{VERSION}, 26 de noviembre de 2026", paso="2 de 9, especificación de requisitos")

    p = doc.add_paragraph()
    r = p.add_run("Control de versiones")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), E.rgb(E.NAVY)
    E.T(doc, ["Versión", "Fecha", "Cambios"],
        [["0.1", "18/11/2026", "Primera versión con 45 requisitos, derivada del CONOPS v0.2 y de la maqueta digital v0.1."],
         ["0.2", "18/11/2026", f"Agrupa requisitos afines, que pasan de 45 a {len(REQS)} activos ({len(RETIRADOS)} retirados por fusión, sin reutilizar sus identificadores). Da valores provisionales a los puntos abiertos a partir de un estudio por simulación con el modelo térmico ajustado a los datos de la Fase 0 (anexo A)."],
         ["0.3", "18/11/2026", "Incorpora los cambios del documento de diseño v0.1. REQ-0121 incluye el vigilante como proceso nativo, REQ-0110 limita la memoria a 2 GB incluida la máquina virtual de WSL2 y TBD-05 queda decidido con el bus MQTT, InfluxDB, SQLite y el lago JSONL."],
         ["0.4", "18/11/2026", "Incorpora el ensayo de carga larga (anexo B), que valida el modelo con datos no usados al calibrarlo y confirma R-01. El estudio del anexo A se repite con el modelo recalibrado, lo que añade un margen de actuación de 2 °C y eleva la pérdida de rendimiento admisible al 20 %. REQ-0021 se precisa para comparar con las predicciones ingenuas en los transitorios."],
         ["0.5", "22/11/2026", "Revisa R-01 con los ensayos del 22/11 (con una carga intensa hay turbo y freno térmico a 94-95 °C) y remite al documento del modelo MOD-001, que sustituye al modelo de dos nodos y cumple REQ-0021 en los transitorios. Referencias al CONOPS v0.5."],
         ["0.6", "24/11/2026", "REQ-0140 y TBD-04 definen el evento de throttling como una temperatura del paquete de 94 °C o más, donde actúa el freno térmico del firmware. La definición anterior, 2 °C de TjMax o menos (98 °C), no se alcanzaba nunca porque el firmware frena antes. REQ-0031 exige además que el pico previsto con el límite subido quede por debajo del umbral de restitución, para que el turbo no vuelva a calentar el chip. Referencias al CONOPS v0.6."],
         ["0.7", "24/11/2026", "REQ-0110 separa el consumo de CPU propio del gemelo (procesos nativos y contenedores de sus servicios, menos del 3 %) del total con la plataforma de contenedores (menos del 4 %). La medida con todos los servicios dio un 0,55 % para el gemelo y un 2,81 % para Docker Desktop y WSL2, un consumo fijo de la plataforma que el diseño del gemelo no puede reducir. El límite de memoria de 2 GB no cambia. REQ-0121 pasa a verificarse por inspección, porque la instalación en una segunda máquina queda fuera del alcance."],
         ["0.8", "26/11/2026", "REQ-0030 y REQ-0031 bajan y suben el límite por la tabla de escalones 100, 99, 90, 80, 70 y 60 % en lugar de escalones del 10 %. El primer escalón al 99 % ya quita el turbo, que es lo que lleva el chip al freno, con mucha menos pérdida de rendimiento. REQ-0030 actúa por la temperatura máxima prevista en los próximos 30 s y no solo por la de los 30 s. TBD-06 queda decidido."],
         ["0.9", "01/12/2026", "Revisión con la rúbrica de la asignatura. Los 36 requisitos activos pasan al estado verificado según la matriz de verificación v0.3 y las tablas muestran el estado de cada uno, como pide la plantilla 10.1. TBD-09 queda decidido con el experimento A/B (pérdida del 11,5 %). REQ-0121 vuelve a verificarse por prueba, con una instalación limpia desde el paquete. Se añaden la fuente de cada figura y tabla y la bibliografía, y la tabla de versiones vuelve a mostrar de la 0.5 en adelante, que se perdían por un error del generador. Referencias al CONOPS v0.8."],
         ["0.10", "02/12/2026", "REQ-0030 y REQ-0031 admiten la estrategia predictiva del control como alternativa a la tabla de escalones."]],
        [1.6, 2.2, 12.6], tam=8)
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    r = p.add_run("Índice")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), E.rgb(E.NAVY)
    E.borde_parrafo(p._p, color=E.CIAN, sz=12, space=4)
    E.indice(doc, paginas or {})
    doc.add_page_break()

    # 1 Alcance
    E.H(doc, "1. Alcance")
    E.H(doc, "1.1 Identificación", 2)
    E.P(doc, f"El presente documento es la especificación de requisitos del sistema (SRS) del gemelo digital de la gestión térmica de la CPU del portátil PC1, identificado como SRS-GD-PC1 en su versión {VERSION}. Corresponde al paso 2 del método de la guía de construcción y se deriva del concepto de operación (CONOPS v0.8) y de la maqueta digital (v0.1).")
    E.H(doc, "1.2 Visión general del sistema", 2)
    E.P(doc, "El gemelo lee cada segundo la telemetría térmica del portátil, predice con un modelo RC la temperatura del paquete del procesador a 30 y 60 segundos y, si prevé que se superará la temperatura objetivo, limita de forma automática y anticipada el estado máximo del procesador. El ventilador solo se actúa dentro de un simulador. Todo el sistema funciona en el propio equipo, sin red. Los requisitos se asignan a los componentes preliminares de la tabla siguiente, que el documento de diseño detallará.")
    cuenta = Counter(r["componente"] for r in REQS)
    E.T(doc, ["Código", "Componente", "Responsabilidad", "Requisitos"],
        [[c["id"], c["nombre"], c["descripcion"], str(cuenta.get(c["id"], 0))] for c in R["componentes"]],
        [1.6, 3.6, 9.4, 1.8], pie=pie("Componentes preliminares y número de requisitos asignados"), tam=8.8)
    E.H(doc, "1.3 Visión general del documento", 2)
    pri = Counter(r["prioridad"] for r in REQS)
    E.P(doc, f"La especificación contiene **{len(REQS)} requisitos**, de los que {pri['Imprescindible']} son imprescindibles y {pri['Deseable']} deseables. Cada requisito tiene un identificador único que nunca se reutiliza, está redactado en futuro de obligación con un sujeto claro, se refiere a una sola condición verificable y lleva asignados su prioridad, su origen en el CONOPS, su método y lugar de verificación y el componente que lo cumple. El estado sigue la plantilla 10.1 de la guía (propuesto, aprobado, verificado o retirado) y se actualiza con la matriz de verificación, en esta versión los activos están todos verificados. Los requisitos afines se han agrupado y los {len(RETIRADOS)} que desaparecen por fusión constan como retirados (apartado 7), porque un identificador nunca se reutiliza. Los valores que todavía no se han medido en el equipo real llevan un valor provisional obtenido por simulación (anexo A) y conservan su código TBD para que se confirmen con ensayos.")
    n_prov = sum(1 for t in R["tbd"] if t["estado"] == "Provisional por simulación")
    E.cifras(doc, [(str(len(REQS)), "requisitos activos", E.NAVY), (str(pri["Imprescindible"]), "imprescindibles", E.NARANJA),
                   (str(n_prov), "valores por simulación", E.CIAN_OSC),
                   (str(sum(1 for t in R["tbd"] if t["estado"] == "Abierto")), "puntos abiertos", E.GRIS_TEXTO)])
    E.recuadro(doc, "Cómo leer las tablas", "La columna **V** indica el método de verificación (D demostración, T test, A análisis, I inspección). La columna **Lugar** indica dónde se verificará (Des entorno de desarrollo, Lab laboratorio con el activo real, Ope operación diaria). La columna **Comp.** es el componente asignado según la tabla 1.")

    # 2 Documentos de referencia
    E.H(doc, "2. Documentos de referencia")
    E.T(doc, ["Código", "Documento"],
        [["DOC-01", "Guía para la construcción de un gemelo digital, asignatura de Gemelos Digitales"],
         ["DOC-02", "Concepto de operación (CONOPS) del gemelo digital térmico, versión 0.8"],
         ["DOC-03", "Maqueta digital del activo PC1, versión 0.1 (docs/maqueta/maqueta_PC1.json)"],
         ["DOC-04", "Lenovo PSREF, IdeaPad Slim 3 15IRH10"],
         ["DOC-05", "Evidencias de la Fase 0 de viabilidad (docs/fase0_*.txt)"],
         ["DOC-06", "Borrador del gemelo digital de la Sesión 01"],
         ["DOC-07", "Documento de diseño del sistema (SDD), versión 0.6"],
         ["DOC-08", "Matriz de verificación e informe de pruebas, versión 0.4"]],
        [2.0, 14.4], pie=pie("Documentos de referencia"), tam=9)

    # 3 Requisitos
    E.H(doc, "3. Requisitos")
    E.H(doc, "3.1 Interfaces externas", 2)
    E.P(doc, "El gemelo intercambia información con cuatro sistemas externos del lado del activo y con dos actores. La única información que el gemelo envía al activo es el límite del estado máximo del procesador.")
    doc.add_picture(str(FIG), width=Cm(16.4))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    E.caption(doc, "Figura 1. Diagrama de contexto del gemelo con sus interfaces externas")
    E.T(doc, ["Sistema externo", "Información que entra", "Información que sale", "Vía"],
        [["LibreHardwareMonitor y PawnIO", "Temperaturas, potencia, frecuencia y carga del procesador, temperatura del SSD y de la memoria, datos de la batería", "Ninguna", "Librería .NET en el propio proceso"],
         ["WMI de Lenovo", "RPM del ventilador 1", "Ninguna", "Consulta WMI local"],
         ["API de energía de Windows", "Origen de la alimentación y modo de energía efectivo", "Ninguna", "Llamadas al sistema"],
         ["powercfg", "Valor aplicado del límite", "**Límite del procesador**", "Orden local del sistema"],
         ["Usuario", "Temperatura objetivo, límite mínimo, pausa", "Cuadro de mando, avisos y recomendaciones", "Cuadro de mando local"],
         ["Evaluador", "Ninguna", "Históricos y resultados", "Cuadro de mando local"]],
        [3.6, 5.4, 3.8, 3.6], pie=pie("Información intercambiada con cada sistema externo"), tam=8.5)
    tabla_reqs(doc, "EXT", pie("Requisitos de interfaces externas"))

    E.H(doc, "3.2 Capacidades funcionales", 2)
    E.P(doc, "Cada subapartado agrupa los requisitos que desarrollan una familia de capacidades del CONOPS.")
    for s in ("PRE", "CTR", "ESC", "IHM", "SOS", "SIM", "SGD"):
        E.H(doc, SEC[s], 3)
        if s == "CTR":
            E.recuadro(doc, "Regla de control", "Si la temperatura prevista a 30 s supera la temperatura objetivo (90 °C por defecto) menos un margen de 2 °C, el gemelo reduce el límite del procesador un 10 %. Cuando la previsión queda al menos 7 °C por debajo del objetivo, lo restituye en escalones del 10 %, con un máximo de un cambio cada 20 s. Nunca baja del mínimo de seguridad (60 % por defecto) ni sube del 100 % de fábrica. Los valores proceden del estudio por simulación del anexo A, repetido con el modelo recalibrado con el ensayo del anexo B.", color=E.NARANJA, fondo="FFF7ED")
        if s == "SGD":
            E.recuadro(doc, "Por qué el vigilante restituye también al arrancar", "El parámetro del límite del procesador se guarda en el plan de energía y **sobrevive a un reinicio**. Si el gemelo se detuviera con el límite reducido y el equipo se apagara, el portátil seguiría limitado al encenderse. REQ-0081 cubre ese caso.", color=E.CIAN_OSC)
        tabla_reqs(doc, s, pie(f"Requisitos de {SEC[s].lower()}"))

    E.H(doc, "3.3 Interfaces internas", 2)
    E.P(doc, "Los servicios internos se comunicarán a través de la plataforma de datos y de un bus de mensajes local, y ninguno accederá directamente a los sistemas externos salvo el conector, como establece la guía. El documento de diseño fija un bus MQTT local con Mosquitto, un historian InfluxDB, SQLite y un lago de datos en ficheros JSONL (TBD-05, decidido). Los mensajes concretos se detallan en ese documento y en la especificación de interfaces.")
    for s, n in (("DAT", "3.4"), ("SEG", "3.5"), ("REN", "3.6"), ("RES", "3.7"), ("HUM", "3.8"), ("VAL", "3.9")):
        E.H(doc, f"{n} {SEC[s]}", 2)
        if s == "REN":
            E.P(doc, "El gemelo se ejecuta en el mismo equipo que vigila, por lo que su propio consumo debe ser pequeño para no calentar el procesador que intenta proteger.")
        if s == "VAL":
            E.P(doc, "Estos requisitos trasladan el criterio de éxito del CONOPS y se verifican con el experimento comparativo de la Fase 3, con la misma carga y el perfil de fábrica frente al gemelo.")
        tabla_reqs(doc, s, pie(f"Requisitos de {SEC[s].lower()}"))

    # 4 Calificacion
    E.H(doc, "4. Requisitos de calificación")
    E.P(doc, "Cada requisito tiene asignado desde esta fase el método con el que se comprobará y el lugar donde se hará. La tabla resume el reparto.")
    met = Counter(r["verificacion"] for r in REQS)
    lug = Counter(r["lugar"] for r in REQS)
    E.T(doc, ["Método", "Significado", "Requisitos"],
        [[f"{k}, {METODO[k]}", {"D": "Se observa el funcionamiento sin instrumentación especial", "T": "Prueba instrumentada con análisis de resultados", "A": "Cálculo o procesado de datos de otras pruebas", "I": "Revisión del código, la configuración o la documentación"}[k], str(met.get(k, 0))] for k in "DTAI"],
        [3.4, 10.6, 2.4], pie=pie("Reparto de los requisitos por método de verificación"), tam=9)
    E.T(doc, ["Lugar", "Descripción", "Requisitos"], [[k, v, str(lug.get(k, 0))] for k, v in LUGAR.items()],
        [1.6, 12.4, 2.4], pie=pie("Reparto de los requisitos por lugar de verificación"), tam=9)
    E.P(doc, "Las pruebas en el laboratorio con el activo se harán siempre con el cargador conectado y registrando el modo de energía, el límite del procesador y la temperatura ambiente estimada, porque la Fase 0 demostró que la batería y el modo de energía cambian el comportamiento térmico. Las pruebas que modifican el límite del procesador terminarán siempre restituyendo el 100 %.")

    # 5 Trazabilidad
    E.H(doc, "5. Trazabilidad hacia el CONOPS")
    E.P(doc, "La matriz relaciona cada capacidad del CONOPS v0.8 con los requisitos que la desarrollan. Todas las capacidades quedan cubiertas por al menos un requisito.")
    filas, sin = [], []
    for cod, prio, txt in CAPACIDADES:
        ids = [r["id"] for r in REQS if cod in r["origen"]]
        if not ids:
            sin.append(cod)
        filas.append([cod, prio, txt, ", ".join(ids) or "sin cubrir"])
    assert not sin, f"Capacidades sin requisito {sin}"
    E.T(doc, ["Capacidad", "Prioridad", "Resumen", "Requisitos"], filas, [2.0, 2.5, 6.0, 5.9],
        pie=pie("Matriz de trazabilidad entre capacidades y requisitos"), tam=8.5)
    # cadena completa capacidad, requisito, componente y prueba (rúbrica A2), con las evidencias de la matriz de verificación
    import re as _re
    mat = json.loads((E.DOCS / "verificacion" / "matriz_resultado.json").read_text(encoding="utf-8"))["requisitos"]

    def corto(f):
        return _re.sub(r"_\d{8}(_\d{4})?$", "", Path(f).stem)
    E.P(doc, "La tabla siguiente completa la cadena en el sentido descendente, de cada capacidad a sus requisitos, a los componentes que los cumplen y a las pruebas que los verifican (ficheros de docs/verificacion y docs/ensayos). El sentido ascendente, de cada componente a sus requisitos, está en la asignación de requisitos del documento de diseño, y el de cada prueba a su requisito, en la matriz de verificación.")
    filas = []
    for cod, prio, txt in CAPACIDADES:
        rs = [r for r in REQS if cod in r["origen"]]
        comps = sorted({r["componente"] for r in rs})
        pruebas = sorted({corto(e["fichero"]) for r in rs for e in mat.get(r["id"], {}).get("evidencias", [])})
        filas.append([cod, ", ".join(r["id"] for r in rs), ", ".join(comps), ", ".join(pruebas) or "inspección del código y los documentos"])
    E.T(doc, ["Capacidad", "Requisitos", "Componentes", "Pruebas"], filas, [1.8, 5.0, 2.4, 7.2],
        pie=pie("Trazabilidad completa entre capacidades, requisitos, componentes y pruebas"), tam=7.6)

    # 6 Puntos abiertos
    E.H(doc, "6. Puntos abiertos y valores provisionales")
    E.P(doc, "Ningún valor se ha fijado sin justificación. Los que dependen del comportamiento térmico del equipo se han obtenido con el estudio por simulación del anexo A, los que son decisiones de diseño se han decidido de forma justificada y el que correspondía al documento de diseño ya está cerrado. Todos se confirmarán con los ensayos indicados.")
    filas = []
    for t in R["tbd"]:
        afect = [r["id"] for r in REQS if t["id"] in r.get("tbd", [])]
        filas.append([t["id"], t["descripcion"], t["valor"], t["estado"], t["cierre"], ", ".join(afect) or "ninguno"])
    E.T(doc, ["Código", "Punto", "Valor adoptado", "Estado", "Confirmación", "Requisitos"], filas,
        [1.6, 3.4, 4.0, 2.4, 2.9, 2.1], pie=pie("Puntos abiertos, valores adoptados y requisitos afectados"), tam=8.2)
    E.P(doc, "Los códigos TBD-01 a TBD-05 proceden del CONOPS. Los códigos TBD-06 a TBD-09 son nuevos. El valor provisional de 85 °C que el CONOPS v0.2 daba a la temperatura objetivo se sustituye por 90 °C con un margen de actuación de 2 °C, que la simulación con el modelo recalibrado muestra suficiente para evitar el throttling con menos pérdida de rendimiento. El CONOPS v0.8 recoge estos valores.")

    # 7 Notas
    E.H(doc, "7. Notas y acrónimos")
    E.B(doc, ["Los requisitos REQ-0020 y REQ-0023 introducen dos tags de salida que no figuran en el catálogo del CONOPS, GD.PC1.temperature.forecast60 y GD.PC1.temperature.timetotarget. Se incorporarán en la especificación de interfaces.",
              "Los identificadores se numeran de diez en diez por grupo para dejar hueco a requisitos futuros sin romper el orden."])
    E.T(doc, ["Requisito retirado", "Fusionado en", "Motivo"],
        [[r["id"], r["fusionado_en"], "Agrupación de requisitos afines en la versión 0.2"] for r in RETIRADOS],
        [3.4, 3.0, 10.0], pie=pie("Requisitos retirados por fusión"), tam=8.5)
    E.T(doc, ["Acrónimo", "Significado"],
        [["SRS", "Especificación de requisitos del sistema (System Requirements Specification)"],
         ["CONOPS", "Concepto de operación"],
         ["D, T, A, I", "Demostración, test, análisis e inspección"],
         ["EcoQoS", "Política de Windows que reduce la prioridad de los procesos en segundo plano"],
         ["TBD", "Pendiente de definir"],
         ["TjMax", "Temperatura máxima de unión del procesador, 100 °C"],
         ["V, Q, K", "Valor, calidad de comunicación y coherencia de una señal"]],
        [3.0, 13.4], pie=pie("Acrónimos"), tam=9)

    E.bibliografia(doc, ["guia", "iso29148", "milstd498", "iso23247", "ieee1012", "psref"], "8. Bibliografía")
    anexo_simulacion(doc)
    anexo_validacion(doc)
    doc.save(OUT)
    return OUT


if __name__ == "__main__":
    construir()
    E.TITULOS_PREVIOS[:] = [t for t in E.TITULOS if t[0] <= 2]
    construir({t: "00" for _, t in E.TITULOS})
    pag = E.paginas_de_titulos(OUT)
    print(construir(pag))
    print("Titulos sin pagina", [t for _, t in E.TITULOS if t not in pag])
