# Genera el documento del modelo MOD-001 (paso 6 de la guía, modelos) con la ficha de modelo, la calibración y la
# validación, a partir de modelos/MOD-001/ficha.json y de los resultados de src/modelo/calibrar.py y validar_mod001.py.
# Uso. python docs/fuentes/generar_modelo.py (tres pasadas para el índice)
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generar_conops as E  # noqa: E402

RAIZ = E.DOCS.parent
sys.path.insert(0, str(RAIZ / "src" / "modelo"))
import rc  # noqa: E402

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.shared import Cm, Pt  # noqa: E402

DOCS = E.DOCS
FICHA = json.loads((RAIZ / "modelos" / "MOD-001" / "ficha.json").read_text(encoding="utf-8"))
PAR = rc.Parametros.cargar()
DIR_V = rc.DIR_MODELO / PAR.version
CAL = json.loads((DIR_V / "calibracion.json").read_text(encoding="utf-8"))
VAL = json.loads((DIR_V / "validacion.json").read_text(encoding="utf-8"))
OUT = DOCS / "Modelo_MOD-001_Gemelo_Termico_Caride_Alex.docx"
VERSION = "0.6"
CLASES = json.loads((DOCS / "ensayos" / "limite_clases_20261124.json").read_text(encoding="utf-8"))
BUCLE = json.loads((DOCS / "ensayos" / "validacion_bucle_cerrado_v11.json").read_text(encoding="utf-8"))
FANT = json.loads((DOCS / "ensayos" / "validacion_fantasma.json").read_text(encoding="utf-8"))
GPU = json.loads((DOCS / "ensayos" / "calibracion_gpu.json").read_text(encoding="utf-8"))
V12 = json.loads((DOCS / "ensayos" / "validacion_v12_bucle.json").read_text(encoding="utf-8"))
MEM = json.loads((DOCS / "ensayos" / "validacion_memoria.json").read_text(encoding="utf-8"))
PICO = json.loads((DOCS / "ensayos" / "validacion_pico.json").read_text(encoding="utf-8"))
FIGS = DOCS / "figuras"
NAVY, CIAN, CIAN_C, NAR, NAR_C, GRIS = "#" + E.NAVY, "#" + E.CIAN_OSC, "#" + E.CIAN_CLARO, "#" + E.NARANJA, "#" + E.NARANJA_CLARO, "#94A3B8"
E.ETIQUETAS.update({"Mejora": (E.VERDE_CLARO, "166534"), "No mejora": (E.ROJO_CLARO, "991B1B"), "Cumple": (E.VERDE_CLARO, "166534"),
                    "No cumple": (E.ROJO_CLARO, "991B1B"), "Calibración": ("F1F5F9", E.NAVY), "Validación": (E.CIAN_CLARO, E.CIAN_OSC),
                    "Cumple en parte": ("FEF9C3", "854D0E")})


def f(x, d=1):
    return "" if x is None else f"{x:.{d}f}".replace(".", ",")


NUM = [0, 0]


def pie(t):
    NUM[0] += 1
    return f"Tabla {NUM[0]}. {t}"


def fig(doc, ruta, texto, ancho=16.0):
    NUM[1] += 1
    doc.add_picture(str(ruta), width=Cm(ancho))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    E.caption(doc, f"Figura {NUM[1]}. {texto}", "elaboración propia con los ensayos sobre el activo PC1 (data/ensayos)")


# ------------------------------------------------------------------ figuras
def figura_circuito(ruta):
    figu, ax = plt.subplots(figsize=(11, 3.6), dpi=200)
    ax.set_xlim(0, 110)
    ax.set_ylim(0, 36)
    ax.axis("off")
    nodos = [(14, "Chip", "Tj", f"Cj {f(PAR.Cj)} J/K", NAR_C, NAR), (44, "Difusor y heatpipe", "Ts", f"Cs {f(PAR.Cs)} J/K", CIAN_C, CIAN),
             (74, "Aletas", "Th", f"Ch {f(PAR.Ch, 0)} J/K", CIAN_C, CIAN), (100, "Aire", "Ta", "no se mide, Ta + b", "#f1f5f9", GRIS)]
    for x, nom, sim, cap, fc, ec in nodos:
        ax.add_patch(FancyBboxPatch((x - 8, 17), 16, 11, boxstyle="round,pad=0.3,rounding_size=1.2", facecolor=fc, edgecolor=ec, lw=1.6))
        ax.text(x, 25, nom, ha="center", va="center", fontsize=8.6, weight="bold", color=NAVY)
        ax.text(x, 21.6, sim, ha="center", va="center", fontsize=8.2, color=NAVY, style="italic")
        ax.text(x, 12.5, cap, ha="center", va="center", fontsize=7.4, color="#334155")
    res = [(22, 36, f"Rjs {f(PAR.Rjs, 2)} K/W"), (52, 66, f"Rsh {f(PAR.Rsh, 2)} K/W"), (82, 92, "Rd(rpm)")]
    for a, b, et in res:
        xs = np.linspace(a + 0.6, b - 0.6, 13)
        ys = 22.5 + np.r_[0, np.tile([1.1, -1.1], 5), 1.1, 0][:13]
        ax.plot([a, a + 0.6], [22.5, 22.5], color=NAVY, lw=1.4)
        ax.plot(xs, ys, color=NAVY, lw=1.4)
        ax.plot([b - 0.6, b], [22.5, 22.5], color=NAVY, lw=1.4)
        ax.text((a + b) / 2, 26.2, et, ha="center", fontsize=7.4, color=NAVY, weight="bold")
    ax.annotate("", xy=(14, 28.6), xytext=(14, 34.5), arrowprops=dict(arrowstyle="-|>", color=NAR, lw=2))
    ax.text(16, 33, "P, potencia del paquete", fontsize=7.8, color=NAR, weight="bold")
    ax.text(87, 31, f"Rd = Rha (2600 / rpm) ^ {f(PAR.exp_rpm)}\nRha {f(PAR.Rha, 2)} K/W", fontsize=7.2, color="#334155", ha="center")
    ax.text(55, 4, "Cada nodo guarda calor en su capacidad y lo cede al siguiente a través de la resistencia térmica. El ventilador solo cambia Rd.",
            ha="center", fontsize=7.6, color="#334155")
    figu.savefig(ruta, bbox_inches="tight", facecolor="white")
    plt.close(figu)


def figura_turbo(ruta, df):
    figu, axs = plt.subplots(1, 3, figsize=(11.5, 3.3), dpi=200, sharey=True)
    for ax, x in zip(axs, [t for t in CAL["turbos"] if t["turbo"]]):
        i0 = x["i0"]
        P = df.P.values
        seg = P[i0 - 60:i0 + 220]
        t = np.arange(-60, 220)
        m = np.empty(len(seg))
        mm = P[i0 - 120:i0 - 60].mean()
        a = 1 - np.exp(-1 / PAR.tau_pl)
        for k, v in enumerate(seg):
            mm += a * (v - mm)
            m[k] = mm
        ax.plot(t, seg, color=NAR, lw=0.8, label="Potencia medida")
        ax.plot(t, m, color=NAVY, lw=1.8, label=f"Media exponencial, tau {f(PAR.tau_pl, 0)} s")
        ax.axhline(PAR.PL1, color=CIAN, ls="--", lw=1)
        ax.axvline(x["fin"], color=GRIS, lw=1, ls=":")
        ax.text(x["fin"] + 4, 45, f"fin del turbo\n{x['fin']} s", fontsize=7, color="#334155")
        ax.set_title(x["fase"].replace("carga_", "Escalón del ") + " %", fontsize=9, color=NAVY, weight="bold")
        ax.set_xlabel("Tiempo desde el inicio de la carga (s)", fontsize=7.5)
        ax.tick_params(labelsize=7)
        ax.spines[["top", "right"]].set_visible(False)
    axs[0].set_ylabel("Potencia del paquete (W)", fontsize=8)
    axs[0].text(-55, PAR.PL1 + 0.8, f"PL1 {f(PAR.PL1)} W", fontsize=7, color=CIAN)
    axs[0].legend(fontsize=7, frameon=False, loc="upper left", bbox_to_anchor=(0, 0.93))
    figu.tight_layout()
    figu.savefig(ruta, facecolor="white")
    plt.close(figu)


def figura_calibracion(ruta, df):
    p2 = PAR.copia(nodos=2, **{k: v for k, v in CAL["dos_nodos"].items() if k != "rmse_simulacion_libre"})
    s3 = rc.Circuito(PAR).simular(df.P.values, df.rpm.values, df["T"].values[0])
    s2 = rc.Circuito(p2).simular(df.P.values, df.rpm.values, df["T"].values[0])
    m = df.t.values / 60
    figu, axs = plt.subplots(2, 1, figsize=(11, 5.6), dpi=200, sharex=True, gridspec_kw=dict(height_ratios=[2.3, 1]))
    axs[0].plot(m, df["T"], ".", ms=1.6, color=GRIS, label="Medida")
    axs[0].plot(m, s2, color=NAR, lw=1.0, label=f"Dos nodos (RMSE {f(CAL['dos_nodos']['rmse_simulacion_libre'], 2)} °C)")
    axs[0].plot(m, s3, color=NAVY, lw=1.2, label=f"Tres nodos (RMSE {f(CAL['rmse_simulacion_libre'], 2)} °C)")
    axs[0].set_ylabel("Temperatura del paquete (°C)", fontsize=8)
    axs[0].legend(fontsize=7.5, frameon=False, ncol=3, loc="lower left", bbox_to_anchor=(0, 1.0))
    axs[1].plot(m, df.P, color=NAR, lw=0.7)
    axs[1].set_ylabel("Potencia (W)", fontsize=8)
    a2 = axs[1].twinx()
    a2.plot(m, df.rpm, color=CIAN, lw=1)
    a2.set_ylabel("RPM", color=CIAN, fontsize=8)
    axs[1].set_xlabel("Tiempo (min)", fontsize=8)
    for a in list(axs) + [a2]:
        a.tick_params(labelsize=7)
        a.spines[["top"]].set_visible(False)
    figu.tight_layout()
    figu.savefig(ruta, facecolor="white")
    plt.close(figu)


def figura_validacion(ruta):
    nombres = [k for k in VAL["conjuntos"]]
    figu, ax = plt.subplots(figsize=(11, 3.6), dpi=200)
    w = 0.26
    for g, k in enumerate(nombres):
        h = VAL["conjuntos"][k]["variantes"]["completo"]["h30"]
        for j, (cl, col, et) in enumerate([("mae_persistencia_transitorios", GRIS, "Persistencia"), ("mae_lineal_transitorios", "#CBD5E1", "Extrapolación lineal"),
                                           ("mae_modelo_transitorios", NAVY, "MOD-001")]):
            v = h[cl]
            if v is None:
                continue
            x = g + (j - 1) * w
            ax.bar(x, min(v, 12), w * 0.92, color=col, label=et if g == 0 else None)
            ax.text(x, min(v, 12) + 0.15, f(v), ha="center", fontsize=6.8)
    ax.axhline(3, color="#B91C1C", lw=1, ls=":")
    ax.text(-0.55, 3.15, "REQ-0021, 3 °C", fontsize=7, color="#B91C1C", ha="left")
    ax.set_xticks(range(len(nombres)))
    ax.set_xticklabels([n.replace(" (calibración)", "\n(calibración)") + f"\n{VAL['conjuntos'][n]['variantes']['completo']['h30']['n_transitorios']} instantes" for n in nombres], fontsize=7)
    ax.set_ylabel("Error medio a 30 s en transitorios (°C)", fontsize=8)
    ax.set_ylim(0, 13)
    ax.legend(fontsize=7.5, frameon=False, ncol=3, loc="lower left", bbox_to_anchor=(0, 1.0))
    ax.tick_params(axis="y", labelsize=7)
    ax.spines[["top", "right"]].set_visible(False)
    figu.tight_layout()
    figu.savefig(ruta, facecolor="white")
    plt.close(figu)


def figura_ejemplo(ruta, df, titulo):
    s = rc.predecir_serie(PAR, df)
    T = df["T"].values
    i_max = int(np.argmax(df.P.rolling(30).mean().fillna(0).values))
    a, b = max(0, i_max - 200), min(len(df), i_max + 260)
    t = df.t.values[a:b] - df.t.values[a]
    figu, ax = plt.subplots(figsize=(11, 3.8), dpi=200)
    ax.plot(t, T[a:b], ".", ms=2.5, color=GRIS, label="Temperatura medida")
    ax.plot(t + 30, s.T30.values[a:b], color=NAVY, lw=1.4, label="Prevista hace 30 s por MOD-001")
    ax.plot(t + 30, T[a:b], color=NAR, lw=0.9, alpha=0.8, label="Persistencia (la de hace 30 s)")
    ax.axhline(90, color=CIAN, lw=0.8, ls="--")
    ax.text(t[0] + 2, 90.6, "objetivo 90 °C", fontsize=7, color=CIAN)
    ax.set_xlim(t[0], t[-1])
    ax.set_xlabel("Tiempo (s)", fontsize=8)
    ax.set_ylabel("Temperatura (°C)", fontsize=8)
    ax.legend(fontsize=7.5, frameon=False, ncol=3, loc="lower left", bbox_to_anchor=(0, 1.0))
    ax.tick_params(labelsize=7)
    ax.spines[["top", "right"]].set_visible(False)
    figu.tight_layout()
    figu.savefig(ruta, facecolor="white")
    plt.close(figu)


# ------------------------------------------------------------------ documento
def construir(paginas=None):
    NUM[:] = [0, 0]
    E.TITULOS.clear()
    esc = rc.cargar_ensayo(RAIZ / "data" / "ensayos" / "escalones_20261122_1447.csv")
    esc = esc[esc.fase != "fin"].reset_index(drop=True)
    variables = sorted((RAIZ / "data" / "ensayos").glob("variable_*[0-9].csv"))
    if paginas is None:
        figura_circuito(FIGS / "mod001_circuito.png")
        figura_turbo(FIGS / "mod001_turbo.png", esc)
        figura_calibracion(FIGS / "mod001_calibracion.png", esc)
        figura_validacion(FIGS / "mod001_validacion.png")
        if variables:
            figura_ejemplo(FIGS / "mod001_ejemplo.png", rc.cargar_ensayo(variables[0]), "Ensayo de validación con carga variable, tramo de carga sostenida")
        else:
            figura_ejemplo(FIGS / "mod001_ejemplo.png", esc, "Ensayo por escalones, escalón del 100 %")
    C = VAL["conjuntos"]
    validacion = {k: v for k, v in C.items() if v["rol"] == "validacion"}
    comp = {k: v["variantes"]["completo"] for k, v in C.items()}
    n_val = sum(v["segundos"] for v in validacion.values())
    tr_m = sum(comp[k]["h30"]["mae_modelo_transitorios"] * comp[k]["h30"]["n_transitorios"] for k in validacion) / sum(comp[k]["h30"]["n_transitorios"] for k in validacion)
    tr_p = sum(comp[k]["h30"]["mae_persistencia_transitorios"] * comp[k]["h30"]["n_transitorios"] for k in validacion) / sum(comp[k]["h30"]["n_transitorios"] for k in validacion)
    mae_v = sum(comp[k]["h30"]["mae_modelo"] * comp[k]["h30"]["n"] for k in validacion) / sum(comp[k]["h30"]["n"] for k in validacion)

    doc = Document()
    E.estilo_base(doc)
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.3)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    E.cabecera_y_pie(sec, f"MOD-001  ·  Gemelo digital térmico  ·  v{VERSION}")
    E.portada(doc, DOCS / "figuras" / "barra_termica.png", titulo="Modelo térmico del procesador", sigla="MOD-001",
              lema="Circuito RC de tres nodos, presupuesto de turbo de la plataforma y observador de Kalman",
              version=f"{VERSION}, 2 de diciembre de 2026", paso="6 de 9, modelos")
    p = doc.add_paragraph()
    r = p.add_run("Control de versiones")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), E.rgb(E.NAVY)
    E.T(doc, ["Versión", "Fecha", "Cambios"], [["0.1", "22/11/2026", f"Primera versión. Modelo v1.0 calibrado con el ensayo por escalones y validado con {len(validacion)} conjuntos de datos no usados al calibrar."],
                                                       ["0.2", "24/11/2026", "Versión v1.1 del modelo con la ley del límite medida al cerrar el bucle (apartado 3.5), la memoria de la demanda, el pico previsto al subir el límite y la previsión con el ventilador virtual al máximo. Validación en bucle cerrado con el experimento A/B (apartado 6.4)."],
                                                       ["0.3", "25/11/2026", "Estimación de la temperatura sin el gemelo (fantasma, apartado 6.5), que el servicio del modelo publica para el cuadro de mando, validada con el experimento A/B."],
                                                       ["0.4", "26/11/2026", "Versión v1.2 del modelo con la potencia de la gráfica integrada y la memoria del pico de potencia al limitar (apartado 6.6), validada con las pruebas de bucle cerrado bc4, bc5 y bc6."],
                                                       ["0.5", "01/12/2026", "Revisión con la rúbrica de la asignatura. Nuevo apartado 8 con la jerarquía de modelos, la ficha del modelo de diagnóstico de la refrigeración (MOD-002) ligado a sus modos de fallo y el encapsulado para su reutilización. Fuente de cada figura y tabla y bibliografía. Referencias a la SRS v0.9, al SDD v0.5 y a la ICD v0.5.",
                                                       ["0.6", "02/12/2026", "El servicio publica también el pico previsto con cada límite de la tabla, para la estrategia predictiva del control, y recalibración automática semanal con aprobación (apartado 8)."]]], [2.0, 2.6, 11.8])
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    r = p.add_run("Índice")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), E.rgb(E.NAVY)
    E.borde_parrafo(p._p, color=E.CIAN, sz=12, space=4)
    E.indice(doc, paginas or {})
    doc.add_page_break()

    # 1
    E.H(doc, "1. Introducción")
    E.P(doc, "El presente documento describe el modelo MOD-001, el núcleo predictivo del gemelo digital de la gestión térmica de la CPU del portátil PC1. Corresponde al paso 6 del método de la guía, construir los modelos, y recoge la ficha de modelo de la plantilla del anexo 10.3, la estructura física, los submodelos, la calibración y la validación con datos que no se usaron para calibrar.")
    E.P(doc, "El modelo responde a la cantidad de interés principal del marco formal (Qt), la temperatura que tendrá el paquete del procesador dentro de 30 y 60 s. Con ella el servicio de control decide si limitar el procesador antes de que el firmware lo frene por su cuenta.")
    E.cifras(doc, [(f(tr_m), "°C de error a 30 s en transitorios", E.NAVY), (f"{(1 - tr_m / tr_p) * 100:.0f} %", "menos error que la persistencia", E.CIAN_OSC),
                   (f"{n_val / 3600:.1f} h".replace(".", ","), "de datos de validación", E.CIAN_OSC), ("< 1 ms", "por predicción", E.NARANJA)])
    E.H(doc, "1.1 Documentos de referencia", 2)
    E.T(doc, ["Código", "Documento"],
        [["DOC-01", "Guía para la construcción de un gemelo digital, apartado 4.6 y anexo 10.3"],
         ["DOC-02", "Especificación de requisitos (SRS) v0.10, REQ-0020 a REQ-0024 y REQ-0060"], ["DOC-03", "Documento de diseño (SDD) v0.6, UD-06 y UD-07"],
         ["DOC-04", "Especificación de interfaces (ICD) v0.6"], ["DOC-05", "Ensayos de carga larga (18/11/2026) y por escalones (22/11/2026)"]],
        [2.0, 14.4], pie=pie("Documentos de referencia"), tam=9)

    # 2 ficha
    E.H(doc, "2. Ficha del modelo")
    E.P(doc, "La ficha sigue la plantilla del anexo 10.3 de la guía. La fuente es modelos/MOD-001/ficha.json y los parámetros calibrados están en modelos/MOD-001/" + PAR.version + "/params.json, de modo que el gemelo y este documento leen siempre los mismos valores.")
    R = FICHA["rangos"]
    filas = [["Identificador", f"**{FICHA['id']}**, {FICHA['nombre'].lower()}"], ["Nivel y clase", f"{FICHA['nivel']}. {FICHA['clase']}"], ["Tipo", FICHA["tipo"]],
             ["Propósito", FICHA["proposito"]], ["Servicios", ", ".join(FICHA["servicios"])],
             ["Entradas", "; ".join(f"{e['nombre'].lower()}{(' (' + e['tag'] + ')') if e['tag'] else ''}" for e in FICHA["entradas"])],
             ["Salidas", "; ".join(f"{s['nombre'].lower()} ({s['tag']})" for s in FICHA["salidas"])],
             ["Lógica", FICHA["logica"]], ["Estados", "; ".join(FICHA["estados"])],
             ["Rango nominal", R["nominal"]], ["Rango validado", R["validado"]], ["Aviso", R["aviso"]], ["Alarma", R["alarma"]],
             ["Calibración", FICHA["calibracion"]], ["Validación", FICHA["validacion"]], ["Ejecución", FICHA["ejecucion"]], ["Revalidación", FICHA["revalidacion"]]]
    E.T(doc, ["Campo", "Contenido"], filas, [3.2, 13.2], pie=pie("Ficha del modelo MOD-001 (plantilla 10.3 de la guía)"), tam=8.4)

    # 3 estructura
    E.H(doc, "3. Estructura del modelo")
    E.H(doc, "3.1 Circuito térmico de tres nodos", 2)
    E.P(doc, "El calor que disipa el procesador recorre tres masas térmicas antes de llegar al aire. El chip, muy pequeño, responde en un segundo. El difusor y los heatpipes tardan unas decenas de segundos y las aletas del disipador varios minutos. Cada masa se representa con una capacidad térmica y cada paso entre masas con una resistencia, como un circuito eléctrico en el que la temperatura hace de tensión y la potencia de corriente.")
    fig(doc, FIGS / "mod001_circuito.png", "Circuito térmico equivalente con los valores calibrados")
    E.T(doc, ["Nodo", "Balance de energía", "Constante de tiempo"],
        [["Chip (Tj)", "Cj por la variación de Tj es igual a la potencia P menos el calor que pasa al difusor, (Tj menos Ts) entre Rjs", f"{f(CAL['tau_chip_s'])} s"],
         ["Difusor (Ts)", "Cs por la variación de Ts es igual al calor que llega del chip menos el que pasa a las aletas, (Ts menos Th) entre Rsh", f"{f(CAL['tau_difusor_s'], 0)} s"],
         ["Aletas (Th)", "Ch por la variación de Th es igual al calor que llega del difusor menos el que se lleva el aire, (Th menos Ta) entre Rd", f"{f(CAL['tau_disipador_s'], 0)} s, unos {CAL['tau_disipador_s'] / 60:.0f} min"],
         ["Aire (Ta)", "Temperatura de referencia efectiva, no se mide. Se calibra un valor fijo y el observador estima su desvío b", ""]],
        [2.6, 10.6, 3.2], pie=pie("Ecuaciones de balance de cada nodo"), tam=8.6)
    E.P(doc, f"El modelo de dos nodos de los estudios previos (chip y disipador) no tenía el nodo intermedio y, por eso, daba la temperatura del chip por estabilizada a los pocos segundos de un cambio de carga, mientras que la medida seguía subiendo durante unos 30 s. Ese intervalo es justo el horizonte de predicción, de modo que se añadió el nodo del difusor. En la simulación libre del ensayo de calibración el error baja de {f(CAL['dos_nodos']['rmse_simulacion_libre'], 2)} a {f(CAL['rmse_simulacion_libre'], 2)} °C y en la predicción a 30 s la mejora se concentra en los transitorios (apartado 6).")
    E.P(doc, "El circuito es lineal para unas RPM dadas, así que se discretiza de forma exacta con la exponencial de matriz, con un paso de 1 s, y las matrices se guardan por valor de RPM. Una predicción a 60 s cuesta menos de un milisegundo.")

    E.H(doc, "3.2 Submodelo de la política de potencia", 2)
    t_ = [x for x in CAL["turbos"] if x["turbo"]]
    E.P(doc, f"El ensayo por escalones descubrió que la potencia no es una entrada libre. Al empezar una carga alta la plataforma deja un turbo de hasta {f(max(x['P_pico'] for x in t_), 0)} W durante 90 a 120 s y después la baja a un límite sostenido de unos {f(PAR.PL1, 0)} W. Ese comportamiento coincide con el presupuesto de turbo de Intel, en el que se permite superar el límite sostenido PL1 mientras la media exponencial de la potencia esté por debajo de él.")
    E.P(doc, f"Para comprobarlo se calculó la media exponencial de la potencia medida con distintas constantes de tiempo. Con tau igual a {f(PAR.tau_pl, 0)} s la media vale {', '.join(f(v) for v in CAL['media_al_fin_del_turbo'])} W en el instante exacto en que acaba cada turbo, es decir, el límite sostenido de {f(PAR.PL1)} W con una dispersión de medio vatio. El escalón del 25 % no llega a PL1 y no tuvo turbo, como predice la regla.")
    fig(doc, FIGS / "mod001_turbo.png", "Turbo y media exponencial de la potencia en los tres escalones con turbo")
    E.P(doc, f"Para predecir, el submodelo proyecta la potencia que pide la carga actual (media de los últimos {f(PAR.suav_P, 0)} s) mientras quede presupuesto y la recorta a PL1 cuando la media lo alcanza. Además el firmware no deja pasar al chip de {f(PAR.T_lim)} °C, la temperatura máxima registrada, en la que se observó que la frecuencia baja. Esa es la temperatura a la que hoy actúa el freno térmico del fabricante y la que el gemelo debe evitar.")
    E.recuadro(doc, "El turbo depende de la carga, no de la batería", "En el ensayo de carga larga del 18/11 la plataforma no dio turbo y no pasó de 21,5 W, y se pensó que se debía a que la batería estaba cargando. El ensayo V2 lo refutó, porque con la batería cargando hubo turbo de hasta 43 W, como en el V1 con la batería llena. La diferencia está en la carga. El 18/11 se usó un bucle de raíces cuadradas en C#, que con la frecuencia en el tope de este modo (3220 MHz) solo consume 21,5 W y no llega a PL1. La carga de los ensayos del 22/11 consume más por ciclo, pide entre 35 y 47 W y agota el presupuesto de turbo. El submodelo cubre los dos casos sin cambios, porque si la demanda no supera PL1 la proyección es constante. En el V2 el turbo duró unos 15 s menos que en el V1, una diferencia que podría deberse a la potencia que toma la carga de la batería y que queda como observación.", color=E.NARANJA, fondo=E.NARANJA_CLARO)

    E.H(doc, "3.3 Curva del ventilador", 2)
    E.P(doc, f"El ventilador lo gobierna el controlador embebido y el gemelo no lo puede mover, pero sí prever qué hará. Se ajustó una curva lineal entre {f(PAR.fan_rpm[0], 0)} RPM a {f(PAR.fan_T[0], 0)} °C y {f(PAR.fan_rpm[1], 0)} RPM a {f(PAR.fan_T[1], 0)} °C, con una subida máxima de {f(PAR.fan_subida, 0)} RPM por segundo y una bajada de {f(PAR.fan_bajada, 0)}, con un error medio de {f(CAL['rmse_ventilador'], 0)} RPM. En los ensayos el ventilador llega pronto a su máximo de 4000 RPM y su efecto sobre la predicción es pequeño, pero el submodelo es la base del ventilador virtual del simulador.")

    E.H(doc, "3.4 Observador de Kalman", 2)
    E.P(doc, "Solo se mide la temperatura del chip, con una resolución de 1 °C. La temperatura del difusor y la de las aletas no se miden y, sin embargo, determinan hacia dónde irá el chip. Un filtro de Kalman las estima cada segundo combinando el circuito con la medida.")
    E.P(doc, "La temperatura ambiente tampoco se mide. Se trata como una referencia efectiva calibrada más un desvío lento b que el filtro estima como un paseo aleatorio. Así el modelo se adapta a una habitación más caliente o más fría, o a una base distinta bajo el portátil, sin recalibrar. Los ruidos del filtro se ajustaron por descenso por coordenadas sobre el error a 30 s del ensayo de calibración.")
    E.T(doc, ["Ruido", "Valor", "Significado"],
        [["Medida", f"{f(PAR.r_med, 2)} °C²", "Varianza de la medida en las mesetas, resolución de 1 °C y ruido del sensor"],
         ["Chip", f"{f(PAR.q_j, 2)} °C²/s", "Cambios rápidos de potencia que el modelo no ve"],
         ["Difusor y aletas", f"{f(PAR.q_s, 3)} y {f(PAR.q_h, 3)} °C²/s", "Errores de los parámetros térmicos"],
         ["Desvío del ambiente", f"{f(PAR.q_b, 4)} °C²/s", "Cambio lento de la temperatura de referencia"]],
        [3.4, 3.2, 9.8], pie=pie("Ruidos del observador"), tam=8.6)

    # 4 calibración
    E.H(doc, "3.5 Efecto del límite del procesador", 2)
    tc = CLASES["tres_clases"]
    E.P(doc, f"El gemelo actúa sobre el estado máximo del procesador, así que el modelo tiene que saber qué potencia habrá con cada límite. La versión v1.0 usaba una relación lineal tomada de la prueba del caso C. Al cerrar el bucle se descubrió que el i7-13620H es híbrido y que Windows guarda un estado máximo por clase de núcleo. El que se escribía solo limitaba los núcleos de eficiencia. Con las tres clases escritas, cualquier límite por debajo del 100 % quita el turbo y deja la frecuencia en ese porcentaje de la base de 2400 MHz. La versión {PAR.version} usa la ley medida, P(L) igual al mínimo entre la demanda y PL1 por L/100, con un retardo de {f(PAR.lim_retardo, 0)} s medido en la prueba de bucle cerrado bc4.")
    filas = [[f"{k} %", f(v["f_media"], 0), f(v["P_media"], 1), f(PAR.PL1 * int(k) / 100, 1), f(v["T_max"], 0)] for k, v in tc.items()]
    E.T(doc, ["Límite", "Frecuencia (MHz)", "Potencia medida (W)", "Potencia de la ley (W)", "T máx. en 30 s (°C)"], filas,
        [2.6, 3.2, 3.6, 3.6, 3.4], pie=pie("Efecto del límite con las tres clases de núcleo, 30 s de carga desde reposo"), tam=8.6)
    E.P(doc, "Tres detalles evitan errores de interpretación. Con el límite puesto, la potencia medida no deja ver si la carga pediría turbo, de modo que el predictor recuerda la demanda que había justo antes de limitar y solo la olvida cuando la potencia cae por debajo del 75 % de la esperable durante 5 s seguidos. Para decidir si se puede subir el límite, el modelo publica el pico de los 30 s siguientes con el escalón subido y no solo el valor a 30 s, porque el turbo calienta el chip en 10 a 15 s y después se agota. Con el simulador, el modelo publica además la temperatura a 30 s con el ventilador virtual al máximo, que el control usa para elegir entre ventilador y límite.")

    E.H(doc, "4. Calibración")
    E.P(doc, f"Se calibró con el ensayo por escalones del 22/11/2026 ({CAL['muestras']} s, carga del 25, 50, 75 y 100 % con mesetas de 8 min y enfriamientos de 5 min, con cargador y batería llena). Los parámetros térmicos se ajustaron por mínimos cuadrados sobre la simulación libre, alimentando el circuito con la potencia y las RPM medidas y sin corregir con la temperatura, que es la prueba más exigente.")
    fig(doc, FIGS / "mod001_calibracion.png", "Simulación libre del ensayo de calibración con dos y tres nodos")
    E.T(doc, ["Parámetro", "Valor", "Parámetro", "Valor"],
        [["Cj, chip", f"{f(PAR.Cj, 2)} J/K", "Rjs, chip a difusor", f"{f(PAR.Rjs, 3)} K/W"],
         ["Cs, difusor", f"{f(PAR.Cs, 1)} J/K", "Rsh, difusor a aletas", f"{f(PAR.Rsh, 3)} K/W"],
         ["Ch, aletas", f"{f(PAR.Ch, 0)} J/K", "Rha, aletas a aire a 2600 RPM", f"{f(PAR.Rha, 3)} K/W"],
         ["Ta efectiva", f"{f(PAR.Ta)} °C", "Resistencia total a 4000 RPM", f"{f(CAL['Rtot_4000'], 2)} K/W"],
         ["PL1", f"{f(PAR.PL1)} W", "tau del turbo", f"{f(PAR.tau_pl, 0)} s"],
         ["Freno térmico", f"{f(PAR.T_lim)} °C", "Suavizado de la demanda", f"{f(PAR.suav_P, 0)} s"]],
        [3.6, 4.6, 4.6, 3.6], pie=pie(f"Parámetros calibrados ({PAR.version})"), tam=8.6)
    E.P(doc, f"La temperatura de referencia efectiva ({f(PAR.Ta)} °C) es más alta que la de la habitación porque recoge el aire precalentado que recircula bajo el portátil y los sesgos del sensor. No es un valor físico que haya que medir, sino un parámetro del modelo, y el observador corrige su desvío en funcionamiento.")

    # 5 validación
    E.H(doc, "5. Método de validación")
    E.P(doc, "El predictor se ejecuta segundo a segundo sobre cada conjunto de datos, exactamente como lo hará el gemelo en vivo, sin ver el futuro. Cada predicción se compara con la temperatura medida 30 y 60 s después y con dos predicciones ingenuas que el modelo debe mejorar para aportar valor.")
    E.B(doc, ["**Persistencia.** La temperatura dentro de 30 s será la de ahora.",
              "**Extrapolación lineal.** La temperatura sigue la pendiente de los últimos 10 s.",
              "**Transitorios (REQ-0021).** Instantes en que la temperatura real cambia 3 °C o más en los 30 s siguientes. Se excluyen los instantes en que la carga de la CPU cambia 15 puntos o más dentro del horizonte, porque ningún predictor puede conocer de antemano lo que hará el usuario. Los cambios que decide la propia plataforma, como el fin del turbo, sí se cuentan, porque el modelo los debe prever.",
              f"**Anticipación.** Episodios en que la temperatura llega a {f(VAL['umbral_anticipacion'], 0)} °C o más y si el gemelo lo había anunciado entre 30 y 5 s antes, junto con las falsas alarmas."])
    E.T(doc, ["Conjunto", "Uso", "Duración", "Contenido"],
        [[k[0].upper() + k[1:], "Calibración" if v["rol"] == "calibracion" else "Validación", f"{v['segundos'] / 60:.0f} min",
          {"escalones": "Escalones del 25 al 100 %, batería llena", "carga larga": "10 min al 100 % con un bucle ligero en C#, sin turbo",
           "caso C,": "Prueba del límite del procesador al 60 %", "carga variable": ("Perfil de juego, compilación y pausas, batería cargando" if " V2" in k else "Perfil de juego, compilación y pausas, batería llena" + (", cortado a los 82 s del primer bloque" if "cortado" in k else "")),
           "uso diario": "Uso real del portátil registrado por el conector"}.get(next((p for p in ("escalones", "carga larga", "caso C,", "carga variable", "uso diario") if k.startswith(p)), ""), "")]
         for k, v in C.items()], [5.0, 2.6, 2.2, 6.6], pie=pie("Conjuntos de datos"), tam=8.4)

    # 6 resultados
    E.H(doc, "6. Resultados")
    E.H(doc, "6.1 Error de predicción", 2)
    filas = []
    for k, v in C.items():
        h, h6 = v["variantes"]["completo"]["h30"], v["variantes"]["completo"]["h60"]
        filas.append([k[0].upper() + k[1:], f(h["mae_modelo"], 2), f(h["mae_persistencia"], 2), f(h["mae_lineal"], 2), f(h6["mae_modelo"], 2), f(h6["mae_persistencia"], 2),
                      "Mejora" if h["mae_modelo"] < h["mae_persistencia"] else "No mejora"])
    E.T(doc, ["Conjunto", "Modelo a 30 s", "Persistencia a 30 s", "Lineal a 30 s", "Modelo a 60 s", "Persistencia a 60 s", "Frente a la persistencia"],
        filas, [3.6, 1.9, 2.1, 1.8, 1.9, 2.1, 3.0], pie=pie("Error absoluto medio en todos los instantes (°C)"), tam=8)
    fig(doc, FIGS / "mod001_validacion.png", "Error medio a 30 s en los transitorios frente a las predicciones ingenuas")
    filas = []
    for k, v in C.items():
        h = v["variantes"]["completo"]["h30"]
        if not h["n_transitorios"]:
            continue
        filas.append([k[0].upper() + k[1:], str(h["n_transitorios"]), f(h["mae_modelo_transitorios"], 2), f(h["mae_persistencia_transitorios"], 2),
                      f(h["mae_lineal_transitorios"], 2), "Cumple" if h["mae_modelo_transitorios"] < 3 else "No cumple"])
    E.T(doc, ["Conjunto", "Instantes", "Modelo", "Persistencia", "Lineal", "REQ-0021, menos de 3 °C"], filas, [4.2, 1.8, 2.0, 2.2, 2.0, 4.2],
        pie=pie("Error absoluto medio a 30 s en los transitorios (°C)"), tam=8.4)
    E.P(doc, f"En los transitorios, que son los instantes que importan para anticipar el freno térmico, el modelo mejora siempre a las dos predicciones ingenuas. En el conjunto de los datos de validación su error medio es de {f(tr_m, 2)} °C frente a {f(tr_p, 2)} °C de la persistencia. La extrapolación lineal es la peor con diferencia, porque el ruido de 1 °C del sensor se amplifica al prolongar la pendiente.")
    E.P(doc, f"En el conjunto de todos los instantes el error medio de validación es de {f(mae_v, 2)} °C. Cuando el equipo está en reposo o en una meseta la temperatura apenas cambia y la persistencia es casi perfecta, de modo que el modelo solo la iguala o queda unas décimas por encima, porque reacciona a picos de potencia de uno o dos segundos que no se mantienen. Es la limitación conocida de suponer que la carga actual continúa.")
    E.H(doc, "6.2 Qué aporta cada pieza", 2)
    var = [("solo_circuito", "Solo el circuito, sin observador ni política"), ("sin_politica", "Sin la política de potencia"),
           ("sin_ventilador", "Sin la curva del ventilador"), ("dos_nodos", "Circuito de dos nodos con el resto igual"), ("completo", "Modelo completo")]
    filas = []
    for clave, et in var:
        fila = [et]
        for k in C:
            h = C[k]["variantes"][clave]["h30"]
            fila.append(f(h["mae_modelo_transitorios"], 2) if h["n_transitorios"] else "")
        filas.append(fila)
    nombres_c = [k.split(" (")[0].split(",")[0] for k in C]
    E.T(doc, ["Variante"] + [n[0].upper() + n[1:] for n in nombres_c], filas, [4.4] + [12.0 / len(C)] * len(C),
        pie=pie("Error medio a 30 s en los transitorios por variante del modelo (°C)"), tam=8)
    def tv(conj, var):
        k = conj
        return f(C[k]["variantes"][var]["h30"]["mae_modelo_transitorios"], 1)
    E.P(doc, f"La política de potencia es la pieza que más aporta en los ensayos con turbo. En el V1 baja el error en los transitorios de {tv('carga variable V1', 'sin_politica')} a {tv('carga variable V1', 'completo')} °C y en el V2 de {tv('carga variable V2', 'sin_politica')} a {tv('carga variable V2', 'completo')} °C, porque predice la bajada a PL1 que ninguna predicción ingenua puede anticipar. El observador aporta sobre todo cuando cambian el ambiente o el estado del disipador, como en la carga larga, donde el circuito solo se queda en {tv('carga larga 18/11', 'solo_circuito')} °C y el modelo completo baja a {tv('carga larga 18/11', 'completo')} °C. El tercer nodo mejora en los ensayos con turbo ({tv('carga variable V1', 'dos_nodos')} frente a {tv('carga variable V1', 'completo')} °C en el V1) y la curva del ventilador apenas cambia el resultado, porque en carga el ventilador llega pronto a su máximo. En el uso diario y en la prueba del caso C las variantes quedan muy próximas.")
    E.H(doc, "6.3 Anticipación de temperaturas altas", 2)
    filas = []
    for k, v in C.items():
        a = v["variantes"]["completo"]["anticipacion"]
        filas.append([k[0].upper() + k[1:], f(a["T_max"]), str(a["episodios"]), str(a["previstos"]), f(a["antelacion_media_s"], 0) if a["antelacion_media_s"] else "", str(a["falsas_alarmas"])])
    E.T(doc, ["Conjunto", "Temperatura máxima (°C)", f"Episodios de {f(VAL['umbral_anticipacion'], 0)} °C o más", "Anunciados", "Antelación media (s)", "Falsas alarmas"],
        filas, [4.2, 2.4, 2.6, 2.0, 2.4, 2.8], pie=pie("Anticipación de temperaturas altas"), tam=8.2)
    E.P(doc, "En el ensayo V1, con la batería llena, el gemelo anunció tres de los cinco episodios, con entre 13 y 23 s de antelación y sin falsas alarmas. En el V2, con el mismo perfil de carga y la batería cargando, anunció los cinco. De los dos que no anunció en el V1, uno empezó 2 s después de que la carga subiera del 55 al 70 %, un cambio que ningún predictor puede conocer, y el otro fue un pico de pocos segundos a 89 °C para el que el modelo preveía 86 °C. En los tres episodios anunciados la temperatura llegó a 94 o 95 °C, donde actúa el freno del firmware, que es el caso que el gemelo debe evitar.")
    fig(doc, FIGS / "mod001_ejemplo.png", "Predicción a 30 s frente a la medida y a la persistencia en un tramo con turbo")

    # 7
    E.H(doc, "6.4 Validación en bucle cerrado", 2)
    b = BUCLE
    E.P(doc, "El experimento A/B del 24/11/2026 aporta datos nuevos, no usados al calibrar, con el mismo perfil de carga variable ejecutado con el perfil de fábrica y con el gemelo actuando. En bucle cerrado hay un efecto propio. La predicción que motiva una orden no se cumple, precisamente porque el control actúa, así que los instantes con un cambio de límite dentro del horizonte no miden el error del modelo y se presentan aparte.")
    filas = [["Perfil de fábrica", str(b["fabrica_abA"]["v1.1"]["n"]), f(b["fabrica_abA"]["v1.0"]["modelo"], 2), f(b["fabrica_abA"]["v1.1"]["modelo"], 2), f(b["fabrica_abA"]["v1.1"]["persistencia"], 2)],
             ["Gemelo, sin cambio de límite", str(b["gemelo_abB_sin_cambio_de_limite"]["v1.1"]["n"]), f(b["gemelo_abB_sin_cambio_de_limite"]["v1.0"]["modelo"], 2),
              f(b["gemelo_abB_sin_cambio_de_limite"]["v1.1"]["modelo"], 2), f(b["gemelo_abB_sin_cambio_de_limite"]["v1.1"]["persistencia"], 2)],
             ["Gemelo, con cambio de límite", str(b["gemelo_abB_con_cambio_de_limite"]["v1.1"]["n"]), f(b["gemelo_abB_con_cambio_de_limite"]["v1.0"]["modelo"], 2),
              f(b["gemelo_abB_con_cambio_de_limite"]["v1.1"]["modelo"], 2), ""]]
    E.T(doc, ["Ensayo", "Transitorios", "v1.0 (°C)", "v1.1 (°C)", "Persistencia (°C)"], filas, [5.4, 2.4, 2.6, 2.6, 3.4],
        pie=pie("Error a 30 s en los transitorios del experimento A/B"), tam=8.6)
    E.P(doc, "Con el gemelo actuando, la versión v1.1 baja el error de 2,67 a 1,75 °C en los instantes sin cambio de límite, menos de la mitad que la persistencia, gracias a la ley del límite medida.")

    E.H(doc, "6.5 Estimación de la temperatura sin el gemelo", 2)
    E.P(doc, "Para enseñar lo que evita el gemelo, el servicio del modelo publica cada segundo GD.PC1.temperature.sin_gemelo, la temperatura que tendría el chip con el límite siempre al 100 %. La calcula la clase rc.Fantasma, que sigue al predictor sincronizado con la telemetría. Mientras el gemelo no limita, o cuando lleva 180 s sin hacerlo, devuelve la temperatura medida. Cuando el gemelo limita, simula por su cuenta el circuito de tres nodos con la demanda que habría sin límite, su propio presupuesto de turbo, el freno del firmware a 94,5 °C y la curva del ventilador.")
    E.P(doc, "La demanda de turbo no se puede observar con el límite puesto, porque por debajo del 100 % no hay turbo. El fantasma recuerda el pico de potencia medida de los últimos 30 s sin límite y lo usa mientras la carga siga saturando el límite. Cada vez que el gemelo suelta el límite el turbo vuelve a verse y el recuerdo se refresca. Sin esta memoria el fantasma subestimaba mucho el turbo, porque el gemelo actúa al empezar cada escalón de carga.")
    fa, fb, ma = FANT["abA_medida_sin_gemelo"], FANT["abB_fantasma_sin_gemelo"], FANT["abB_medida_con_gemelo"]
    E.T(doc, ["Serie", "s a 94 °C o más", "s a 90 °C o más", "Máxima (°C)", "Media (°C)"],
        [["Medida sin gemelo (abA)", str(fa["s_94"]), str(fa["s_90"]), f(fa["Tmax"], 1), f(fa["media"], 1)],
         ["Fantasma de la sesión con gemelo (abB)", str(fb["s_94"]), str(fb["s_90"]), f(fb["Tmax"], 1), f(fb["media"], 1)],
         ["Medida con gemelo (abB)", str(ma["s_94"]), str(ma["s_90"]), f(ma["Tmax"], 1), f(ma["media"], 1)]],
        [6.4, 2.6, 2.6, 2.4, 2.4], pie=pie("Validación del fantasma con el experimento A/B (src/modelo/validar_fantasma.py)"), tam=8.6)
    E.P(doc, f"Como las dos mitades del A/B tienen la misma carga, el fantasma de la sesión con gemelo debería parecerse a la medida sin gemelo. Se queda corto, {fb['s_94']} s a 94 °C o más frente a {fa['s_94']} s y {fb['s_90']} s a 90 °C o más frente a {fa['s_90']} s, así que lo que muestra el cuadro de mando es una cota prudente de lo evitado y nunca lo exagera. En la sesión sin gemelo, donde el límite no baja, el fantasma coincide con la medida (error medio de {f(FANT['abA_fantasma_frente_a_medida_mae'], 2)} °C).")

    E.H(doc, "6.6 Versión v1.2, gráfica integrada y memoria del pico", 2)
    g5, g6 = GPU["bc5_cuadro_de_mando_abierto"], GPU["bc6_cerrado"]
    E.P(doc, f"La prueba bc5 del 25/11 tocó el freno 4 s con el cuadro de mando 3D abierto en el mismo portátil. La gráfica integrada va en el mismo encapsulado que la CPU y su potencia no baja al limitar el estado máximo del procesador. Con el límite al 90 % y la misma frecuencia de {g5['f_media']} MHz, el paquete consumía {f(g5['P_media'], 1)} W con la gráfica al {f(g5['gpu_media'], 0)} % y {f(g6['P_media'], 1)} W con ella parada (bc6). De ahí sale k_gpu de {f(GPU['k_gpu_W_por_punto'], 2)} W por punto de carga de la gráfica (PC1.GPU.load), una parte fija de la potencia que la ley del límite ya no escala.")
    E.P(doc, "Además, al limitar, el predictor recordaba como demanda al 100 % la demanda suavizada del instante de la orden, que aún subía porque el gemelo actúa al empezar el escalón de carga. Desde la v1.2 recuerda el pico de potencia de la CPU de los últimos 30 s sin límite, igual que el fantasma del apartado 6.5. Con las dos mejoras el pico previsto al volver al 100 %, el único escalón que devuelve el turbo, queda más alto y más cerca de lo que pasó.")
    filas = [[et, f(V12[et]["gpu_media_en_carga"], 1), f(V12[et]["v1.1"]["pico_subir_minimo_en_carga"], 1), f(V12[et]["v1.2"]["pico_subir_minimo_en_carga"], 1),
              "sí" if V12[et]["v1.2"]["permite_subir_al_acabar"] else ("no aplica" if V12[et]["v1.2"]["permite_subir_al_acabar"] is None else "no")] for et in ("bc4", "bc5", "bc6")]
    E.T(doc, ["Prueba", "Gráfica (%)", "Pico mínimo v1.1 (°C)", "Pico mínimo v1.2 (°C)", "Permite subir al acabar"], filas, [2.0, 2.4, 3.6, 3.6, 4.4],
        pie=pie("Pico previsto al volver al 100 % en los segundos con el límite puesto durante la carga (src/modelo/validar_v12.py)"), tam=8.6)
    E.P(doc, "Ninguna versión habría permitido volver al 100 % durante la carga (umbral de 83 °C), pero en bc5 la v1.1 se quedaba a 0,3 °C del umbral y en vivo, con otra secuencia de órdenes, lo cruzó. La v1.2 deja unos 5 °C de margen y sigue permitiendo subir al acabar la carga. En los ensayos de validación del apartado 6.1, sin gráfica y sin límite, la v1.2 da exactamente los mismos errores que la v1.1.")

    E.P(doc, "La primera repetición del A/B con la v1.2 y el escalón del 99 % (abB2, 26/11) volvió a tocar el freno 38 s. Todos los segundos a 94 °C fueron con el límite al 100 %, después de que el control lo subiera con la carga aún alta. La causa estaba fuera de las ecuaciones. El conector lee el límite aplicado cada 5 s en un hilo aparte y vacía esa cola una vez por segundo, así que una lectura tomada justo antes de aplicar una orden podía llegar al modelo después de ella. El predictor creía entonces que se había vuelto al 100 % y borraba la demanda recordada, y al rato preveía que subir el límite era seguro. Los errores que siguieron llevaron el modelo a alarma y el control, por seguridad, dejó de actuar.")
    E.P(doc, "Se corrigió con una guarda en el predictor y en el control, que descartan durante 6 s una lectura del límite que contradice la última orden, y con una memoria de la demanda más física (memo_carga). La demanda recordada se guarda con la carga de CPU de ese momento, se escala con la carga actual y solo se olvida con la CPU casi en reposo, porque con el límite puesto la potencia medida no indica si la carga pediría turbo.")
    filas = []
    for et in ("abB2", "abB"):
        for nombre in ("lectura caducada, sin guarda (como en vivo)", "lectura caducada, con guarda y memo_carga"):
            x = MEM[et][nombre]
            filas.append([et, nombre.replace("lectura caducada, ", "").capitalize(), str(x["vueltas_al_100"]), f"{x['con_freno_y_permitidas']} de {x['con_freno_despues']}",
                          f"{x['sin_freno_y_permitidas']} de {x['vueltas_al_100'] - x['con_freno_despues']}"])
    E.T(doc, ["Prueba", "Predictor", "Vueltas al 100 %", "Con freno después, permitidas", "Sin freno, permitidas"], filas, [1.6, 5.0, 2.6, 3.6, 3.2],
        pie=pie("Vueltas al 100 % reproducidas con la lectura caducada que hubo en vivo (src/modelo/validar_memoria.py)"), tam=8.6)
    E.P(doc, "Sin la guarda se reproducen las tres vueltas que acabaron en freno en abB2. Con la guarda y memo_carga solo queda permitida la del segundo 742, con la carga en un bloque del 10 %, que es correcta. El freno que la sigue viene del bloque al 100 % posterior y de la vuelta del segundo 783, que ya queda bloqueada. Las vueltas seguras al acabar una carga se siguen permitiendo.")
    E.P(doc, "La segunda repetición (abB3) bajó a 2 s a 94 °C, en un episodio en que el gemelo no llegó a actuar. Con turbo a carga parcial la temperatura a 30 s se quedaba en unos 77 °C, porque el modelo espera que el turbo acabe antes, mientras el pico dentro de esos 30 s ya pasaba de 88 °C. Desde entonces el modelo publica ese pico (GD.PC1.temperature.max30) y el control actúa por el mayor de los dos.")
    ra, rb = PICO["regla_T30"], PICO["regla_pico_30"]
    E.T(doc, ["Regla", "Episodios de 94 °C anticipados", "Antelación media (s)", "Falsas alarmas", "Segundos disparada"],
        [["Temperatura a 30 s", f"{ra['anticipados']} de {ra['de']}", f(ra["antelacion_media_s"], 1), str(ra["falsas_alarmas"]), str(ra["s_disparada"])],
         ["Pico dentro de los 30 s", f"{rb['anticipados']} de {rb['de']}", f(rb["antelacion_media_s"], 1), str(rb["falsas_alarmas"]), str(rb["s_disparada"])]],
        [4.2, 3.6, 2.8, 2.6, 3.2], pie=pie("Reglas de actuación sobre la mitad de fábrica del A/B del 26/11, abA2 (src/modelo/validar_pico.py)"), tam=8.6)

    E.H(doc, "7. Rango de validez y limitaciones")
    E.B(doc, ["**Rango validado.** " + R["validado"] + ".",
              "**Carga futura.** El modelo supone que la carga que pide el usuario se mantiene. Si la carga cambia dentro del horizonte el error crece, como en cualquier predictor. Por eso REQ-0021 se evalúa sin esos instantes y el control usa histéresis.",
              "**Acciones del propio gemelo.** El predictor recibe las órdenes del control y aplica la ley del límite medida (apartado 3.5). Tras una orden la predicción ya incluye su efecto. Los instantes con un cambio de límite dentro del horizonte no sirven para medir el error, porque la predicción que motivó la orden no llega a cumplirse.",
              "**Sensor de 1 °C.** La resolución del sensor fija un suelo de error de unas décimas que ningún modelo puede bajar.",
              "**Modos de energía.** Solo se ha calibrado en el modo de máxima eficiencia. Un cambio de modo o de BIOS obliga a revalidar, como indica la ficha."])
    E.H(doc, "8. Jerarquía de modelos, diagnóstico y encapsulado")
    E.P(doc, "MOD-001 no trabaja solo. Sobre él se apoyan otros tres usos del mismo circuito, con un nivel y un propósito distintos, y un modelo de diagnóstico que lo toma como referencia del estado sano de la refrigeración.")
    E.T(doc, ["Modelo", "Nivel y tipo", "Pregunta que responde", "Servicio que lo usa"],
        [["MOD-001 predictor", "2, sistema térmico del paquete. Comportamiento, físico con observador", "Qué temperatura habrá dentro de 30 y 60 s y cuál será el pico", "Modelo (UD-06) y control (UD-08)"],
         ["MOD-001 escenarios", "2, sistema. Comportamiento, simulación a 10 min con una copia del estado", "Qué pasaría si la carga sigue, si se cambia el límite o si se suben las RPM", "Escenarios (UD-10)"],
         ["MOD-001 fantasma", "2, sistema. Comportamiento, contrafactual", "Qué temperatura habría si el gemelo no hubiera actuado (apartado 6.5)", "Modelo y cuadro de mando"],
         ["MOD-001 activo virtual", "1, activo completo simulado con ventilador actuable", "Cómo respondería el portátil a órdenes de ventilador que el real no admite", "Simulador (UD-11)"],
         ["MOD-002 diagnóstico", "3, equipo de refrigeración (disipador, pasta y ventiladores). Diagnóstico basado en reglas sobre el modelo", "Si la refrigeración se ha degradado y cuándo convendrá limpiarla", "Diagnóstico (UD-07)"]],
        [3.0, 4.6, 5.0, 3.8], pie=pie("Jerarquía de modelos del gemelo"), tam=8.2)
    E.P(doc, "**Modelo de diagnóstico MOD-002.** Relaciona una señal derivada, la resistencia térmica efectiva del conjunto, con los modos de fallo de la refrigeración. Su ficha sigue la plantilla 10.3.")
    E.T(doc, ["Campo", "Contenido"],
        [["Identificador y versión", "MOD-002 v1.0 (src/diagnostico/servicio.py y tendencia.py), referencia MOD-001 v1.2"],
         ["Nivel", "3, equipo de refrigeración. Diagnóstico"],
         ["Propósito y servicio", "Detectar la degradación de la refrigeración y estimar cuándo limpiar el disipador o cambiar la pasta (REQ-0060, capacidad SOS-02). Lo usa el diagnóstico y lo muestran el cuadro de mando y las alertas"],
         ["Tipo", "Reglas sobre una magnitud física calculada con el modelo de comportamiento"],
         ["Entradas", "PC1.CPU.temperature (°C), PC1.CPU.power (W), PC1.CPU.load (%), PC1.FAN1.rpm y la temperatura ambiente efectiva de MOD-001 (°C)"],
         ["Salidas", "GD.PC1.diag.resistencia (K/W), GD.PC1.diag.resistencia.desvio (fracción), GD.PC1.diag.mantenimiento (estado y fecha prevista), alertas DIA-RESISTENCIA y DIA-MANTENIMIENTO"],
         ["Lógica", "En cada carga sostenida (carga del 80 % o más, potencia estable dentro del 25 % y temperatura estable en 1,5 °C durante 120 s) calcula (T menos Ta) entre P y la compara con la resistencia de MOD-001 a las mismas RPM. Guarda cada medida y ajusta una recta del desvío frente al tiempo"],
         ["Modos de fallo", "Polvo en las aletas o en la toma de aire, pasta térmica seca, ventilador con menos caudal y superficie de apoyo que tapa la entrada de aire. Todos suben la resistencia. Una habitación más caliente también la sube aparentemente, porque el ambiente no se mide"],
         ["Rangos y criterios", "Aviso DIA-RESISTENCIA con un desvío de más del 15 % (unos 1,7 °C a 22 W). Tendencia con 5 medidas en 3 días o más. Aviso DIA-MANTENIMIENTO si la fecha prevista para llegar al 15 % cae dentro de 30 días"],
         ["Calibración", "Sin parámetros propios. La referencia es la resistencia de MOD-001, que se recalibra con cada revalidación"],
         ["Validación", "Prueba rc1 del 26/11 (docs/verificacion/prueba_resistencia_20261126.json), 1,587, 1,572 y 1,617 K/W medidos frente a 1,604 del modelo, desvíos del -1,1, -2,0 y +0,8 %, sin aviso con la refrigeración sana. Un aviso del 25/11 con un desvío del -17 %, en el sentido de una refrigeración mejor, muestra que el criterio también reacciona a errores de la potencia o del ambiente. La respuesta ante una degradación real no se ha ensayado, porque exigiría degradar el equipo"],
         ["Ejecución", "Casi real, una medida cada 120 s de carga sostenida, tendencia al arrancar, cada hora y con cada medida"],
         ["Revalidación", "Tras cada limpieza o cambio de pasta, que fija una nueva referencia, y siempre que se recalibre MOD-001"]],
        [3.6, 12.8], pie=pie("Ficha del modelo de diagnóstico MOD-002 (plantilla 10.3 de la guía)"), tam=8.2)
    E.P(doc, "**Encapsulado para su reutilización.** El modelo está encapsulado en la librería src/modelo/rc.py, sin dependencias del bus, con las clases Parametros, Circuito, PoliticaPotencia, Observador, Predictor y Fantasma y los parámetros de cada versión en modelos/MOD-001/vX.Y/params.json. La misma librería la usan el servicio del modelo, el de escenarios, el simulador, el diagnóstico y todos los scripts de calibración y validación, de modo que lo que se valida es exactamente lo que se ejecuta. Hacia fuera se ofrece como servicio con API, los tags GD.PC1.temperature.* en el bus (entre ellos el pico previsto con cada límite de la tabla, que usa la estrategia predictiva del control) y las peticiones de escenario por gd/pc1/escenario/peticion. Se valoró exportarlo como FMU según el estándar FMI 3.0, pero ninguna herramienta del proyecto la consumiría y el observador y la política de turbo con memoria no encajan en un intercambio de modelos sin estado.")
    E.P(doc, "**Recalibración automática.** Cada 7 días src/modelo/recalibrar.py toma del historian los tramos de uso real con carga, reajusta Ta, Rsh y Rha (las magnitudes que cambian con el polvo, la pasta, la superficie de apoyo o la estación) dentro de cotas estrechas y valida la candidata con el tercio más reciente de los datos y con el ensayo V2. Solo la propone si mejora el error a 30 s en transitorios al menos 0,1 °C, cumple REQ-0021 y no empeora más de 0,2 °C la referencia, y nunca la adopta sola, la aprueba o la descarta el administrador con su PIN. La primera ejecución, con 15 tramos de la semana del 25/11 al 02/12, no propuso nada. La candidata reducía el error de la simulación libre de 1,29 a 1,19 °C, pero en transitorios predecía peor (3,96 frente a 3,93 °C) y empeoraba 0,81 °C la referencia. Ajustar mejor la simulación no basta, hay que validar con el predictor completo.")
    E.H(doc, "9. Conclusiones")
    E.P(doc, f"MOD-001 predice la temperatura del paquete a 30 s con un error medio de {f(mae_v, 2)} °C en datos no usados al calibrar y de {f(tr_m, 2)} °C en los transitorios, donde mejora a la persistencia en un {(1 - tr_m / tr_p) * 100:.0f} %. Aporta valor frente a las predicciones ingenuas justo donde el gemelo lo necesita, al empezar una carga alta y al acabar el turbo, y aprende de los datos una regla de la plataforma, el presupuesto de turbo con PL1 de {f(PAR.PL1, 0)} W y tau de {f(PAR.tau_pl, 0)} s, que no aparece en ninguna especificación del fabricante.")
    E.bibliografia(doc, ["guia", "incropera", "kalman", "scipy", "hyndman", "intel", "rasheed", "fmi"], "10. Bibliografía")
    doc.save(OUT)
    return OUT


if __name__ == "__main__":
    construir()
    E.TITULOS_PREVIOS[:] = [t for t in E.TITULOS if t[0] <= 2]
    construir({t: "00" for _, t in E.TITULOS})
    pag = E.paginas_de_titulos(OUT)
    print(construir(pag))
    print("Titulos sin pagina", [t for _, t in E.TITULOS if t not in pag])
