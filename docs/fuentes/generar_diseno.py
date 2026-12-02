# Genera el documento de diseno (paso 3 de la guia) a partir de docs/diseno/arquitectura.json y de
# docs/requisitos/requisitos.json. Reutiliza el estilo del CONOPS. Uso. python docs/fuentes/generar_diseno.py
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generar_conops as E  # noqa: E402

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.shared import Cm, Pt  # noqa: E402

DOCS = E.DOCS
A = json.loads((DOCS / "diseno" / "arquitectura.json").read_text(encoding="utf-8"))
R = json.loads((DOCS / "requisitos" / "requisitos.json").read_text(encoding="utf-8"))
REQS = [r for r in R["requisitos"] if r.get("estado") != "Retirado"]
COMP = {c["id"]: c for c in R["componentes"]}
UD = {u["id"]: u for u in A["unidades"]}
UD_DE = defaultdict(list)
for u in A["unidades"]:
    UD_DE[u["componente"]].append(u["id"])
UD_DE["SIS"] = ["todas"]
OUT = DOCS / "Diseno_Gemelo_Termico_Caride_Alex.docx"
FIGS = DOCS / "figuras"
VERSION = A["documento"]["version"]

NAVY, CIAN, CIAN_C, NAR, NAR_C = "#" + E.NAVY, "#" + E.CIAN_OSC, "#" + E.CIAN_CLARO, "#" + E.NARANJA, "#" + E.NARANJA_CLARO
GRIS, GRIS_C, TXT = "#94a3b8", "#f1f5f9", "#1e293b"
ESTILO = {"contenedor": (CIAN_C, CIAN), "nativo": (NAR_C, NAR), "fichero": (GRIS_C, GRIS), "externo": ("#FFF7ED", "#c2410c")}

E.ETIQUETAS.update({"nativo": (E.NARANJA_CLARO, "9A3412"), "contenedor": (E.CIAN_CLARO, E.CIAN_OSC),
                    "sí": (E.VERDE_CLARO, "166534"), "no": ("F1F5F9", E.GRIS_TEXTO)})


def caja(ax, x, y, w, h, tit, sub="", tipo="contenedor", tt=8.2, ts=6.8, ls="-", lw=1.4):
    fc, ec = ESTILO[tipo]
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=0.9", facecolor=fc,
                                edgecolor=ec, linewidth=lw, linestyle=ls))
    if sub:
        ax.text(x + w / 2, y + h * 0.66, tit, ha="center", va="center", fontsize=tt, weight="bold", color=NAVY)
        ax.text(x + w / 2, y + h * 0.30, sub, ha="center", va="center", fontsize=ts, color="#334155", linespacing=1.15)
    else:
        ax.text(x + w / 2, y + h / 2, tit, ha="center", va="center", fontsize=tt, weight="bold", color=NAVY)


def leyenda(ax, x0, y0, paso=24):
    for k, (tipo, txt) in enumerate((("nativo", "proceso nativo de Windows"), ("contenedor", "contenedor Docker"),
                                     ("fichero", "datos y ficheros"), ("externo", "sistema externo del activo"))):
        fc, ec = ESTILO[tipo]
        ax.add_patch(FancyBboxPatch((x0 + k * paso, y0), 3.4, 2.2, boxstyle="round,pad=0.1,rounding_size=0.4", facecolor=fc, edgecolor=ec, linewidth=1.3))
        ax.text(x0 + k * paso + 4.4, y0 + 1.1, txt, va="center", fontsize=7.4, color="#334155")


# ---------------------------------------------------------------- figura 1, capas
def fig_capas(ruta):
    fig, ax = plt.subplots(figsize=(12.5, 8.8), dpi=200)
    ax.set_xlim(0, 125)
    ax.set_ylim(0, 88)
    ax.axis("off")
    capas = [(6, "Interfaz", 72), (5, "Servicios", 59), (4, "Modelos y maqueta", 46), (3, "Plataforma de datos", 33),
             (2, "Adquisición y edge", 20), (1, "Activo y sensores", 7)]
    for n, nombre, y in capas:
        ax.add_patch(FancyBboxPatch((1, y), 101, 11, boxstyle="round,pad=0.2,rounding_size=1.0",
                                    facecolor="#f8fafc" if n % 2 else "white", edgecolor="#e2e8f0", linewidth=1))
        ax.add_patch(FancyBboxPatch((1, y), 15, 11, boxstyle="round,pad=0.2,rounding_size=1.0", facecolor=NAVY, edgecolor=NAVY))
        ax.text(8.5, y + 7.3, f"CAPA {n}", ha="center", va="center", fontsize=7.5, weight="bold", color="#22d3ee")
        ax.text(8.5, y + 3.8, nombre, ha="center", va="center", fontsize=7.6, color="white", wrap=True)

    def fila(y, items, x0=19, ancho=81):
        n = len(items)
        w = (ancho - 2.0 * (n - 1)) / n
        tt = 8.2 if n <= 2 else (7.3 if n == 4 else 6.7)
        ts = 6.8 if n <= 4 else 6.2
        for k, (tit, sub, tipo, *ls) in enumerate(items):
            caja(ax, x0 + k * (w + 2.0), y + 1.6, w, 7.8, tit, sub, tipo, tt=tt, ts=ts, ls=ls[0] if ls else "-")

    fila(72, [("UD-12 gd-ihm", "cuadro de mando 3D, puerto 8550", "nativo")])
    fila(59, [("UD-08 gd-control", "regla con histéresis y latido", "contenedor"), ("UD-09 gd-alertas", "avisos e informes", "contenedor"),
              ("UD-10 gd-escenarios", "qué pasaría si", "contenedor"), ("UD-07 gd-diagnostico", "reglas y versiones", "contenedor")])
    fila(46, [("UD-06 gd-modelo", "RC de dos nodos, MOD-001", "contenedor"), ("UD-11 gd-simulador", "solo en el perfil sim", "contenedor", "--"),
              ("Repositorio de modelos", "parámetros versionados", "fichero"), ("Maqueta digital", "maqueta_PC1.json", "fichero")])
    fila(33, [("UD-03 mosquitto", "bus MQTT, puerto 1883", "contenedor"), ("UD-05 gd-registrador", "lago, historian y eventos", "contenedor"),
              ("UD-04 influxdb", "series, puerto 8086", "contenedor"), ("SQLite", "config, auditoría", "fichero"), ("Lago JSONL", "dato crudo diario", "fichero")])
    fila(20, [("UD-01 gd-conector", "lectura, V Q K y única escritura del límite", "nativo"),
              ("UD-02 gd-vigilante", "latido y vuelta al 100 % de fábrica", "nativo")])
    fila(7, [("LibreHardwareMonitor", "y PawnIO", "externo"), ("WMI de Lenovo", "RPM del ventilador", "externo"),
             ("API de energía", "alimentación y modo", "externo"), ("API de energía", "estado máximo, 3 clases", "externo")])
    # transversal
    ax.add_patch(FancyBboxPatch((105, 7), 19, 76, boxstyle="round,pad=0.2,rounding_size=1.0", facecolor="#ECFEFF", edgecolor=CIAN, linewidth=1.2))
    ax.text(114.5, 80.5, "TRANSVERSAL", ha="center", va="center", fontsize=8.5, weight="bold", color=CIAN)
    items = ["Reloj NTP y\nmarcas UTC", "Latidos y\nvigilancia", "Log centralizado\nde incidencias", "Solo interfaz\nlocal, sin red",
             "Usuario y clave\npor servicio", "Listas blancas\nde escritura", "Perfiles\nreal y sim", "Límites de CPU\ny memoria"]
    for k, t in enumerate(items):
        yy = 74 - k * 8.6
        ax.add_patch(FancyBboxPatch((106.5, yy - 3.2), 16, 6.4, boxstyle="round,pad=0.15,rounding_size=0.6", facecolor="white", edgecolor="#a5f3fc", linewidth=0.9))
        ax.text(114.5, yy, t, ha="center", va="center", fontsize=6.9, color=NAVY, linespacing=1.1)
    ax.text(62.5, 87, "Arquitectura por capas del gemelo digital térmico", ha="center", va="top", fontsize=12, weight="bold", color=NAVY)
    leyenda(ax, 14, 2)
    fig.savefig(ruta, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- figura 2, despliegue
def fig_despliegue(ruta):
    fig, ax = plt.subplots(figsize=(12.5, 7.8), dpi=200)
    ax.set_xlim(0, 125)
    ax.set_ylim(0, 78)
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((1, 3), 106, 66, boxstyle="round,pad=0.3,rounding_size=1.6", facecolor="white", edgecolor=NAVY, linewidth=2.2))
    ax.add_patch(FancyBboxPatch((1, 63), 106, 6, boxstyle="round,pad=0.3,rounding_size=1.6", facecolor=NAVY, edgecolor=NAVY))
    ax.text(54, 66, "PC1  ·  Lenovo IdeaPad Slim 3 15IRH10  ·  Windows 11 Home  ·  activo y nodo de ejecución a la vez", ha="center", va="center", fontsize=9, weight="bold", color="white")
    # nativo
    ax.add_patch(FancyBboxPatch((3, 14), 30, 46, boxstyle="round,pad=0.3,rounding_size=1.2", facecolor="#FFF7ED", edgecolor=NAR, linewidth=1.3))
    ax.text(18, 57.5, "PROCESOS NATIVOS", ha="center", va="center", fontsize=8.5, weight="bold", color=NAR)
    ax.text(18, 54.6, "Programador de tareas de Windows", ha="center", va="center", fontsize=7, color="#7c2d12")
    caja(ax, 5, 42, 26, 9.5, "UD-02 gd-vigilante", "al arrancar el sistema, SYSTEM\nsolo puede escribir el 100 %", "nativo")
    caja(ax, 5, 29, 26, 9.5, "UD-01 gd-conector", "al iniciar sesión, privilegios máximos\nlímite entre 60 y 100 %", "nativo")
    caja(ax, 5, 16.5, 26, 9, "Acceso al hardware", "LibreHardwareMonitor, PawnIO,\nWMI de Lenovo y API de energía", "externo")
    ax.plot([18, 18], [29, 25.5], color=NAR, lw=1.3)
    # contenedores
    ax.add_patch(FancyBboxPatch((36, 14), 69, 46, boxstyle="round,pad=0.3,rounding_size=1.2", facecolor="#F0F9FF", edgecolor=CIAN, linewidth=1.3))
    ax.text(70.5, 57.5, "WSL2  ·  DOCKER DESKTOP  ·  DOCKER COMPOSE", ha="center", va="center", fontsize=8.5, weight="bold", color=CIAN)
    ax.text(70.5, 54.6, "red interna gd-net, puertos publicados solo en la interfaz local, memoria de WSL2 acotada a 1,5 GB", ha="center", va="center", fontsize=7, color=CIAN)
    cont = [("mosquitto", "UD-03 · 1883"), ("influxdb", "UD-04 · 8086"), ("gd-registrador", "UD-05"), ("gd-ihm", "UD-12 · 8550"),
            ("gd-modelo", "UD-06"), ("gd-control", "UD-08"), ("gd-diagnostico", "UD-07"), ("gd-alertas", "UD-09"),
            ("gd-escenarios", "UD-10"), ("gd-simulador", "UD-11 · perfil sim")]
    for k, (n, s) in enumerate(cont):
        col, fil = k % 4, k // 4
        x = 38.5 + col * 16.4
        y = 43 - fil * 12.5
        caja(ax, x, y, 14.6, 9, n, s, "contenedor", tt=7.8, ls="--" if "sim" in s else "-")
    # volumenes
    ax.add_patch(FancyBboxPatch((3, 5), 102, 7, boxstyle="round,pad=0.2,rounding_size=1.0", facecolor=GRIS_C, edgecolor=GRIS, linewidth=1))
    ax.text(54, 8.5, "VOLÚMENES EN DISCO   data/lago  ·  data/influx  ·  data/sqlite  ·  modelos  ·  docs/maqueta (solo lectura)  ·  config/.env (credenciales, fuera de git)",
            ha="center", va="center", fontsize=7.3, color=NAVY)
    # enlaces
    ax.plot([31, 38.5], [33.7, 47.5], color=NAVY, lw=1.6)
    ax.text(34.2, 41.5, "MQTT", fontsize=7, color=NAVY, rotation=0, ha="center", bbox=dict(facecolor="white", edgecolor="none", pad=0.5))
    ax.plot([31, 38.5], [46.7, 49.5], color=NAVY, lw=1.2, ls=":")
    ax.text(34.5, 50.2, "latidos", fontsize=6.6, color=NAVY, ha="center")
    # usuario
    caja(ax, 110, 46, 14, 9, "Usuario", "navegador local", "fichero")
    ax.plot([110, 102.1], [50.5, 47.5], color=NAVY, lw=1.6)
    ax.text(110.5, 43, "interfaz local,\npuerto 8550", fontsize=6.6, color=NAVY, ha="left")
    ax.text(62.5, 77, "Despliegue del gemelo en el portátil", ha="center", va="top", fontsize=12, weight="bold", color=NAVY)
    fig.savefig(ruta, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- figura 3, secuencia del lazo
def fig_secuencia(ruta):
    fig, ax = plt.subplots(figsize=(12.5, 7.6), dpi=200)
    ax.set_xlim(0, 125)
    ax.set_ylim(0, 76)
    ax.axis("off")
    part = [("Sensores", "externo"), ("Conector", "nativo"), ("Bus MQTT", "contenedor"), ("Registrador", "contenedor"),
            ("Modelo", "contenedor"), ("Control", "contenedor"), ("Vigilante", "nativo"), ("API de energía", "externo")]
    xs = np.linspace(8, 117, len(part))
    X = {n: x for (n, _), x in zip(part, xs)}
    for (n, t), x in zip(part, xs):
        caja(ax, x - 6.2, 64, 12.4, 6, n, tipo=t, tt=8)
        ax.plot([x, x], [64, 4], color="#cbd5e1", lw=1.1, ls=(0, (4, 3)), zorder=0)

    def msg(a, b, y, texto, n=None, color=NAVY):
        ax.plot([X[a], X[b]], [y, y], color=color, lw=1.7, zorder=2)
        ax.plot([X[b]], [y], "o", ms=6.5, color=color, zorder=3)
        ax.plot([X[a]], [y], "s", ms=3.5, color=color, zorder=3)
        xm = (X[a] + X[b]) / 2
        ax.text(xm, y + 1.1, texto, ha="center", va="bottom", fontsize=7.1, color=color)
        if n is not None:
            ax.add_patch(plt.Circle((min(X[a], X[b]) - 3.2, y), 1.6, color=color, zorder=3))
            ax.text(min(X[a], X[b]) - 3.2, y, str(n), ha="center", va="center", fontsize=7, color="white", weight="bold", zorder=4)

    msg("Sensores", "Conector", 58, "lectura cada 1 s", 1)
    msg("Conector", "Bus MQTT", 53, "tags con V, Q, K y marca UTC", 2)
    msg("Bus MQTT", "Registrador", 48, "lago e historian", 3)
    msg("Bus MQTT", "Modelo", 44, "", None)
    ax.text((X["Registrador"] + X["Modelo"]) / 2, 41.2, "temperatura, potencia y RPM", ha="center", va="top", fontsize=7.1, color=NAVY)
    msg("Modelo", "Bus MQTT", 36, "predicción a 30 y 60 s", 4, color=CIAN)
    msg("Bus MQTT", "Control", 32, "predicción", 5, color=CIAN)
    msg("Control", "Bus MQTT", 27, "orden de límite y latido", 6, color=NAR)
    msg("Bus MQTT", "Conector", 22, "orden", 7, color=NAR)
    msg("Bus MQTT", "Vigilante", 22, "latido", None, color=NAR)
    msg("Conector", "API de energía", 16, "validación de lista blanca y escritura", 8, color=NAR)
    msg("API de energía", "Conector", 11, "valor aplicado", 9, color=NAVY)
    msg("Conector", "Bus MQTT", 7, "confirmación", None, color=NAVY)
    ax.add_patch(FancyBboxPatch((96, 30), 26, 12, boxstyle="round,pad=0.3,rounding_size=1.0", facecolor="#FFF7ED", edgecolor=NAR, linewidth=1.2))
    ax.text(109, 38.6, "Pasos 4 a 9", ha="center", va="center", fontsize=8, weight="bold", color=NAR)
    ax.text(109, 34, "unos 0,5 s estimados\nfrente a 2 s de REQ-0030", ha="center", va="center", fontsize=7.2, color="#7c2d12")
    ax.text(62.5, 75.5, "Secuencia de un ciclo de predicción y control", ha="center", va="top", fontsize=12, weight="bold", color=NAVY)
    ax.text(62.5, 72.3, "Cada línea es un mensaje. El cuadrado marca el emisor y el círculo el destino.", ha="center", va="top", fontsize=8, color="#334155")
    fig.savefig(ruta, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- figura 4, tiempos
def fig_tiempos(ruta):
    fig, axs = plt.subplots(1, 2, figsize=(12.5, 4.6), dpi=200, gridspec_kw=dict(width_ratios=[1.15, 1]))
    pasos = A["presupuesto_lazo_ms"]
    ini = np.cumsum([0] + [p["ms"] for p in pasos[:-1]])
    colores = [NAVY, CIAN, CIAN, NAR, NAR, NAR, NAVY]
    for k, (p, x0) in enumerate(zip(pasos, ini)):
        axs[0].barh(len(pasos) - 1 - k, p["ms"], left=x0, color=colores[k], height=0.62)
        axs[0].text(x0 + p["ms"] + 15, len(pasos) - 1 - k, f"{p['ms']} ms", va="center", fontsize=7.4, color=TXT)
    total = sum(p["ms"] for p in pasos)
    axs[0].axvline(1000, color="#B91C1C", lw=1, ls=":")
    axs[0].text(1010, 6.4, "REQ-0013\nconfirmación en 1 s", fontsize=7, color="#B91C1C", va="top")
    axs[0].set_yticks(range(len(pasos)))
    axs[0].set_yticklabels([p["paso"] for p in reversed(pasos)], fontsize=7.6)
    axs[0].set_xlim(0, 1400)
    axs[0].set_xlabel("Tiempo acumulado (ms)", fontsize=8)
    axs[0].set_title(f"Presupuesto del lazo, unos {total} ms en total", fontsize=9.5, color=NAVY, weight="bold", loc="left")
    arr = A["arranque_s"]
    for k, p in enumerate(arr):
        c = NAR if "igilante" in p["paso"] or "onector" in p["paso"] else (CIAN if "ontrol pasa" not in p["paso"] else NAVY)
        axs[1].barh(len(arr) - 1 - k, p["fin"] - p["inicio"], left=p["inicio"], color=c, height=0.62)
    axs[1].set_yticks(range(len(arr)))
    axs[1].set_yticklabels([p["paso"] for p in reversed(arr)], fontsize=7.6)
    axs[1].set_xlabel("Segundos desde el arranque de Windows (estimados)", fontsize=8)
    axs[1].set_title("Arranque ordenado", fontsize=9.5, color=NAVY, weight="bold", loc="left")
    for a in axs:
        a.spines[["top", "right"]].set_visible(False)
        a.tick_params(axis="x", labelsize=7.5)
    fig.tight_layout()
    fig.savefig(ruta, facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- documento
NUM = [0]


def pie(t):
    NUM[0] += 1
    return f"Tabla {NUM[0]}. {t}"


def figura(doc, ruta, texto, ancho=16.4):
    doc.add_picture(str(ruta), width=Cm(ancho))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    E.caption(doc, texto)


def construir(paginas=None):
    NUM[0] = 0
    E.TITULOS.clear()
    f1, f2, f3, f4 = (FIGS / n for n in ("diseno_capas.png", "diseno_despliegue.png", "diseno_secuencia.png", "diseno_tiempos.png"))
    fig_capas(f1)
    fig_despliegue(f2)
    fig_secuencia(f3)
    fig_tiempos(f4)
    doc = Document()
    E.estilo_base(doc)
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.3)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    E.cabecera_y_pie(sec, f"SDD  ·  Gemelo digital térmico  ·  v{VERSION}")
    E.portada(doc, DOCS / "figuras" / "barra_termica.png", titulo="Documento de diseño", sigla="SDD",
              lema="Decisiones, arquitectura, flujos e interfaces del gemelo, del sensor a la pantalla",
              version=f"{VERSION}, 2 de diciembre de 2026", paso="3 de 9, arquitectura y diseño")
    p = doc.add_paragraph()
    r = p.add_run("Control de versiones")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), E.rgb(E.NAVY)
    E.T(doc, ["Versión", "Fecha", "Cambios"], [["0.1", "18/11/2026", "Primera versión, derivada del CONOPS v0.3, de la SRS v0.3 y de la maqueta digital v0.1. Cierra el punto abierto TBD-05."],
                                           ["0.2", "24/11/2026", "Recoge lo aprendido al cerrar el bucle. Decisiones D-14 (escritura por la API de energía en las tres clases de núcleo), D-15 (prioridad alta), D-16 (temas propios del activo virtual), D-17 (elección del actuador), D-18 (relanzamiento del vigilante) y D-19 (diagnóstico, alertas y escenarios en un solo contenedor por consumo de CPU). D-09 pasa a un cuadro de mando 3D en React servido por un proceso nativo. Referencias a la SRS y al CONOPS v0.6."],
                                           ["0.3", "25/11/2026", "Decisión D-20 sobre las mejoras del cuadro de mando (temperatura sin el gemelo calculada por el modelo, temperatura por núcleo en una sola señal, contexto de cada orden del control y repetición de episodios del historian)."],
                                           ["0.4", "26/11/2026", "Decisiones D-21 (tabla de escalones del límite con el primer escalón al 99 %) D-22 (mantenimiento predictivo de la refrigeración en el diagnóstico) y D-23 (realimentación del límite caducada). El modelo pasa a la v1.2 con la potencia de la gráfica integrada. Referencias a la SRS v0.8."],
                                           ["0.5", "01/12/2026", "Revisión con la rúbrica de la asignatura. Nuevo apartado 3.2 con los principios de la guía aplicados (orientación a servicios, un único conector por sistema externo, lago de datos antes del procesamiento, mínimo privilegio, calidad del dato y separación de entornos). Fuente de cada figura y tabla, remisión al glosario común y bibliografía. Se quita la tabla histórica de cambios a la SRS v0.3 y se actualizan los riesgos. Referencias al CONOPS v0.8 y a la SRS v0.9.",
                                           ["0.6", "02/12/2026", "Decisiones D-24, avisos de Windows desde el servidor del cuadro de mando, D-25, estrategia predictiva del control elegible, y D-26, recalibración automática del modelo con aprobación del administrador."]]], [1.6, 2.2, 12.6], tam=8)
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
    E.P(doc, f"El presente documento es el documento de diseño del sistema (SDD) del gemelo digital de la gestión térmica de la CPU del portátil PC1, identificado como SDD-GD-PC1 en su versión {VERSION}. Corresponde al paso 3 del método de la guía de construcción y traduce los requisitos de la SRS en componentes, decisiones justificadas, flujos e interfaces.")
    E.H(doc, "1.2 Visión general del sistema", 2)
    E.P(doc, "El gemelo se ejecuta en el mismo portátil que vigila. Dos procesos nativos de Windows hablan con el hardware, el conector, que lee los sensores y aplica el límite del procesador, y el vigilante, que devuelve el equipo a la configuración de fábrica si algo falla. El resto de servicios (bus de mensajes, almacenamiento, modelo, control, alertas, escenarios, simulador y cuadro de mando) se ejecuta en contenedores. Todos se comunican por un bus MQTT local y nada sale del equipo.")
    nat = sum(1 for u in A["unidades"] if u["tipo"] == "nativo")
    E.cifras(doc, [(str(len(A["decisiones"])), "decisiones de diseño", E.NAVY), (str(nat), "procesos nativos", E.NARANJA),
                   (str(len(A["unidades"]) - nat), "contenedores", E.CIAN_OSC), (str(len(REQS)), "requisitos asignados", E.GRIS_TEXTO)])
    E.recuadro(doc, "La idea en una frase", "Solo dos procesos tocan el hardware y cada uno tiene su lista blanca. El conector puede mover el límite entre el 60 y el 100 %, y el vigilante solo puede devolverlo al 100 %. Todo lo demás vive en contenedores, se comunica por un bus local y se puede reproducir en otra máquina con el simulador.")
    E.H(doc, "1.3 Visión general del documento", 2)
    E.P(doc, "El documento sigue la estructura mínima del documento de diseño de la guía. Recoge las decisiones de diseño, la arquitectura con sus elementos de configuración hardware y software, el concepto de ejecución con los flujos críticos, el diseño de las interfaces internas y externas y la asignación de cada requisito a los componentes que lo cumplen. Los datos de la arquitectura se guardan en docs/diseno/arquitectura.json, del que se generan las tablas y figuras. El cuerpo (apartados 1 a 9) se ciñe a la extensión de 8 a 15 páginas que orienta la tabla 7.1 de la guía.")

    # 2 Referencias
    E.H(doc, "2. Documentos de referencia")
    E.T(doc, ["Código", "Documento"],
        [["DOC-01", "Guía para la construcción de un gemelo digital, asignatura de Gemelos Digitales"],
         ["DOC-02", "Concepto de operación (CONOPS) del gemelo digital térmico, versión 0.8"],
         ["DOC-03", "Especificación de requisitos del sistema (SRS), versión 0.10"],
         ["DOC-04", "Maqueta digital del activo PC1, versión 0.1"],
         ["DOC-05", "Evidencias de la Fase 0 y estudio preliminar por simulación (anexo A de la SRS)"]],
        [2.0, 14.4], pie=pie("Documentos de referencia"), tam=9)

    # 3 Decisiones
    E.H(doc, "3. Decisiones de diseño")
    E.P(doc, "Antes de dibujar componentes se fijan las decisiones que afectan a todo el sistema, cada una con su justificación, las alternativas descartadas y los requisitos que la motivan.")
    filas = [[f"**{d['id']}** {d['tema']}", d["decision"], d["justificacion"] + " Se descarta " + d["alternativas"][0].lower() + d["alternativas"][1:] + ".", ", ".join(d["requisitos"])] for d in A["decisiones"]]
    E.T(doc, ["Decisión", "Qué se decide", "Por qué", "Requisitos"], filas, [2.6, 5.6, 6.0, 2.2],
        pie=pie("Decisiones de diseño del sistema"), tam=8, primera_negrita=False)
    E.H(doc, "3.1 Dimensionado del almacenamiento", 2)
    n_tags = 27
    pts_dia = n_tags * 86400
    E.P(doc, f"Siguiendo la guía, el almacenamiento se dimensiona a partir del número de tags, su frecuencia y la retención exigida (REQ-0091), con un margen de al menos el doble. Se consideran {n_tags} tags a 1 s, los 22 del catálogo del CONOPS y de la SRS más 5 de reserva.")
    E.T(doc, ["Concepto", "Cálculo", "Resultado"],
        [["Puntos por día", f"{n_tags} tags por 86.400 s", f"{pts_dia / 1e6:.2f} millones".replace(".", ",")],
         ["Puntos en 120 días", "por 120 días", f"{pts_dia * 120 / 1e6:.0f} millones"],
         ["Historian InfluxDB", "unos 3 bytes por punto comprimido", f"{pts_dia * 120 * 3 / 1e9:.1f} GB".replace(".", ",")],
         ["Lago de datos JSONL", "unos 120 bytes por mensaje, comprimido a la décima parte al cerrar el día", f"{pts_dia * 120 * 12 / 1e9:.1f} GB".replace(".", ",")],
         ["Reserva con margen del doble", "historian más lago, por dos", f"{(pts_dia * 120 * 15 / 1e9) * 2:.0f} GB"],
         ["Espacio libre en el disco", "unidad C del equipo", "667 GB"]],
        [4.4, 7.6, 4.4], pie=pie("Dimensionado del almacenamiento para 120 días a 1 s"), tam=8.8)
    E.H(doc, "3.2 Principios de la guía aplicados", 2)
    E.P(doc, "La guía propone varios principios de arquitectura. La tabla indica cómo se aplica cada uno en el gemelo, dónde se decide y la única excepción que se ha admitido.")
    E.T(doc, ["Principio", "Cómo se aplica", "Dónde"],
        [["Orientación a servicios", "Cada función es un servicio con una sola responsabilidad (conector, registrador, modelo, control, alertas, diagnóstico, escenarios, simulador y cuadro de mando). Solo se comunican por el bus con mensajes publicados en temas, cada uno con su usuario, su lista de acceso y su latido, de modo que se puede parar, sustituir o reiniciar uno sin tocar los demás", "D-01, D-02, D-19, UD-01 a UD-12"],
         ["Un único conector por sistema externo", "LibreHardwareMonitor, la WMI de Lenovo y la API de energía de Windows solo se leen desde el conector, que es el único que convierte sus datos en tags con V, Q y K y el único escritor ordinario. La excepción es el vigilante, que escribe el 100 % por la API de energía sin pasar por el conector ni por el bus, de forma deliberada, para que la vuelta a fábrica no dependa de ellos", "D-06, D-07, UD-01, UD-02"],
         ["Lago de datos antes del procesamiento", "El registrador guarda cada mensaje del bus tal como llega en el lago JSONL diario y después en el historian. Ningún servicio modifica los datos brutos y las salidas del gemelo se guardan aparte con el prefijo GD. Así cualquier ensayo se puede volver a procesar con otra versión del modelo, como se hizo al validar MOD-001 v1.1 y v1.2 con los datos del A/B", "D-03, UD-05"],
         ["Mínimo privilegio y confianza cero en local", "Todo escucha en 127.0.0.1, el bus no admite conexiones anónimas, cada servicio solo puede publicar en sus temas, las credenciales están fuera del control de versiones y la escritura sobre el activo pasa por una lista blanca del 60 al 100 %", "D-06, D-10"],
         ["Calidad del dato y tiempo único", "Cada señal lleva valor, calidad y coherencia con marca temporal UTC tomada en el conector, y los servicios descartan las muestras con calidad mala o demasiado antiguas", "D-05, D-11"],
         ["Separación de entornos", "El perfil sim de Docker Compose levanta el activo virtual con sus propios temas y nunca toca el límite real, lo que permite desarrollar y demostrar sin el activo. El perfil real es el de operación", "D-12, D-16"]],
        [3.4, 10.4, 2.6], pie=pie("Principios de arquitectura de la guía y su aplicación"), tam=8.2)

    # 4 Arquitectura
    E.H(doc, "4. Diseño de la arquitectura")
    E.H(doc, "4.1 Arquitectura por capas", 2)
    E.P(doc, "La arquitectura sigue las seis capas y la capa transversal de la guía. El color de cada caja indica cómo se despliega, lo que deja a la vista que solo la capa de adquisición necesita procesos nativos.")
    figura(doc, f1, "Figura 1. Arquitectura por capas con las unidades de despliegue")
    E.H(doc, "4.2 Elementos de configuración hardware", 2)
    E.T(doc, ["Elemento", "Descripción", "Papel"],
        [["HWCI-01", "Portátil Lenovo IdeaPad Slim 3 15IRH10 (PC1), 16 GB de memoria y SSD de 1 TB", "Activo físico y nodo de ejecución del gemelo a la vez"],
         ["HWCI-02", "Adaptador de corriente de 65 W", "Obligatorio en los ensayos de calibración y validación"]],
        [2.4, 8.6, 5.4], pie=pie("Elementos de configuración hardware"), tam=8.8)
    E.recuadro(doc, "Punto único de fallo", "El portátil es a la vez el activo y el nodo de ejecución. Si se apaga o se suspende, el gemelo se detiene con él, pero el riesgo es acotado porque el vigilante restituye el 100 % al volver a arrancar (REQ-0080). La pérdida de datos se limita al tiempo apagado, y las copias de data/ y de los modelos se hacen en un disco externo.", color=E.NARANJA, fondo="FFF7ED")
    E.H(doc, "4.3 Elementos de configuración software", 2)
    filas = [[u["id"], u["nombre"], u["tipo"], u["componente"], u["ejecucion"], u["tecnologia"], u["recursos"]] for u in A["unidades"]]
    E.T(doc, ["Unidad", "Nombre", "Tipo", "Comp.", "Ejecución", "Tecnología", "Límite de recursos"], filas,
        [1.5, 2.4, 1.9, 1.2, 3.4, 3.6, 2.4], pie=pie("Unidades de despliegue software"), tam=7.6)
    E.H(doc, "4.4 Despliegue", 2)
    E.P(doc, "Los procesos nativos se registran en el Programador de tareas de Windows. El vigilante arranca con el sistema y el conector al iniciar sesión, ambos con privilegios elevados porque los necesita LibreHardwareMonitor, y con prioridad alta para no perder ciclos frente a la carga (D-15). El vigilante tiene además un disparador cada minuto para volver si termina (D-18). Los contenedores se describen en un único fichero de Docker Compose con dos perfiles, real y sim, y publican sus puertos solo en la interfaz local.")
    figura(doc, f2, "Figura 2. Despliegue de las unidades en el portátil")
    E.P(doc, "Los límites de recursos de la tabla de unidades de despliegue son techos, no consumos esperados. Con el perfil real suman unos 1,1 GB de memoria, por debajo de los 1,5 GB a los que se acota la máquina virtual de WSL2, y el consumo medio de CPU se estimaba entre el 1 y el 2 %. La medida real con todos los servicios dio un 0,55 % para los procesos del gemelo y un 2,81 % para Docker Desktop y la máquina virtual de WSL2, que no dependen del diseño. Por eso la SRS v0.7 separa en REQ-0110 el consumo propio del gemelo (menos del 3 %) del total con la plataforma (menos del 4 %), después de juntar los servicios ligeros en un contenedor (D-19).")
    E.H(doc, "4.5 Relación entre capacidades y componentes", 2)
    E.P(doc, "La tabla comprueba que el diseño cubre lo que promete el CONOPS. Para cada capacidad se indican los componentes que la implementan, obtenidos de los requisitos que la desarrollan.")
    caps = defaultdict(set)
    for r in REQS:
        for o in r["origen"]:
            caps[o].add(r["componente"])
    orden = sorted(caps, key=lambda c: (["OPE", "SOS", "ADI", "SGD", "PLA"].index(c[:3]), c))
    filas = [[c, ", ".join(sorted(caps[c])), ", ".join(sorted({x for k in caps[c] for x in UD_DE[k]}))] for c in orden]
    E.T(doc, ["Capacidad", "Componentes", "Unidades de despliegue"], filas, [2.6, 6.0, 7.8], pie=pie("Capacidades del CONOPS y componentes que las implementan"), tam=8.5)

    # 5 Concepto de ejecucion
    E.H(doc, "5. Concepto de ejecución")
    E.P(doc, "Este apartado describe la arquitectura dinámica, es decir, los flujos que tienen que funcionar para que el gemelo cumpla su propósito. Siguen los flujos mínimos de la guía más el lazo de control propio de este gemelo.")
    E.H(doc, "5.1 Recogida, predicción y control", 2)
    E.P(doc, "Cada segundo el conector lee los sensores, asigna la calidad y la coherencia de cada valor y publica los tags. El registrador los guarda primero en el lago y después en el historian, y el modelo calcula la predicción a 30 y 60 s. El control compara la predicción con la temperatura objetivo y, si procede, publica una orden de límite, que el conector valida contra su lista blanca, aplica con powercfg y confirma leyendo el valor aplicado.")
    figura(doc, f3, "Figura 3. Secuencia de un ciclo de predicción y control")
    E.P(doc, "El presupuesto de tiempos de la figura 4 estima unos 0,65 s desde la lectura hasta la confirmación, Desde la decisión D-14 la escritura con la API de energía tarda unos 50 ms y el límite actúa sobre la frecuencia en 1 s, medido en la prueba bc4. Queda margen frente a los 2 s de REQ-0030 y el segundo de REQ-0013. El efecto físico sobre la temperatura, de 8 a 12 s según la Fase 0, no forma parte del presupuesto porque ya lo anticipa el horizonte de predicción de 30 s.")
    figura(doc, f4, "Figura 4. Presupuesto de tiempos del lazo y arranque ordenado del sistema")
    E.H(doc, "5.2 Vuelta a fábrica", 2)
    E.B(doc, ["El control publica un latido cada segundo. Si el vigilante pierde cinco latidos seguidos, o no consigue conectar con el bus, restituye el 100 % directamente con la API de energía en las tres clases de núcleo, sin pasar por el conector (D-06, D-07 y D-14).",
              "Al arrancar Windows, el vigilante restituye el 100 % antes de que exista ningún otro servicio, porque el límite sobrevive a los reinicios (REQ-0080).",
              "Al pausar el modo automático desde el cuadro de mando, o al detenerse el control de forma ordenada, el propio control publica una orden del 100 % antes de salir.",
              "El control no actúa si la última temperatura válida tiene más de 3 s, y el conector marca esas muestras con el código de coherencia 50 (REQ-0083)."])
    E.H(doc, "5.3 Alertas e incidencias", 2)
    E.P(doc, "Cualquier servicio publica sus avisos en el tema de alertas con un nivel de importancia. El servicio de alertas los clasifica, los guarda en SQLite, los filtra por rol y los entrega al cuadro de mando, que los muestra en una lista con su origen y su motivo. Las incidencias técnicas de cada servicio se escriben además en un log centralizado que el administrador puede consultar (REQ-0084).")
    E.H(doc, "5.4 Arranque y parada", 2)
    E.P(doc, "El arranque es automático y ordenado tras el encendido. Primero el vigilante deja el equipo en su configuración de fábrica, después Docker levanta el bus y el historian, luego los servicios de backend y por último la interfaz. El conector espera a que el bus esté disponible y el control no pasa a modo automático hasta recibir datos frescos. La parada se ordena desde un único punto, el cuadro de mando con rol de administrador, y se propaga como un mensaje que cada servicio atiende cerrando de forma controlada.")
    E.H(doc, "5.5 Sincronización de modelos y de la maqueta", 2)
    E.P(doc, "Los parámetros del modelo se guardan en el repositorio de modelos, una carpeta por versión con su ficha y su error de validación. El servicio del modelo carga al arrancar la versión marcada como vigente. La maqueta digital se monta en modo solo lectura y el diagnóstico compara al arrancar la configuración real (BIOS, firmware y módulos) con la registrada, avisando de cualquier discrepancia (REQ-0085).")
    E.H(doc, "5.6 Actualizaciones y entornos", 2)
    E.P(doc, "Todo el código, los modelos y los documentos se gestionan con git. Una versión nueva se prueba primero con el perfil sim, que hace de entorno de desarrollo, y solo después se despliega con el perfil real. Cada versión del gemelo se identifica con una etiqueta y se puede restaurar volviendo a ella y reconstruyendo las imágenes.")

    # 6 Interfaces
    E.H(doc, "6. Diseño de interfaces")
    E.H(doc, "6.1 Interfaces externas", 2)
    E.T(doc, ["Sistema externo", "Método de acceso", "Frecuencia", "Si falla"],
        [["LibreHardwareMonitor y PawnIO", "Librería .NET cargada con pythonnet dentro del conector", "1 s", "Calidad 1 en las muestras afectadas y alerta"],
         ["WMI de Lenovo", "LENOVO_OTHER_METHOD, función GetFeatureValue con el identificador 0x04030001", "2 s", "Calidad 1 en las RPM, el resto sigue"],
         ["API de energía de Windows", "GetSystemPowerStatus y PowerGetEffectiveOverlayScheme con ctypes", "5 s", "Calidad 1 en esos tags"],
         ["API de energía (powrprof)", "PowerWriteACValueIndex y PowerWriteDCValueIndex del estado máximo de las tres clases de núcleo, PowerSetActiveScheme y lectura del valor aplicado", "Por orden", "Rechazo con motivo y alerta, el vigilante queda como respaldo"]],
        [3.6, 6.8, 1.8, 4.2], pie=pie("Interfaces externas"), tam=8.3)
    E.H(doc, "6.2 Bus interno", 2)
    E.P(doc, "Los servicios internos se comunican únicamente por el bus MQTT, con temas jerárquicos que siguen la nomenclatura de la maqueta. Ningún servicio accede a la base de datos de otro.")
    filas = [[t["tema"], t["publica"], t["consume"], t["retenido"], t["qos"], t["frecuencia"]] for t in A["temas"]]
    E.T(doc, ["Tema", "Publica", "Consume", "Retenido", "QoS", "Frecuencia"], filas, [4.4, 2.8, 3.6, 1.6, 1.0, 3.0],
        pie=pie("Temas del bus MQTT"), tam=7.8)
    E.H(doc, "6.3 Formato de los mensajes", 2)
    E.P(doc, "Todas las señales viajan con el mismo formato, la estructura de tag de la guía, con el nombre del tag, el valor, la calidad de comunicación Q, el código de coherencia K, la marca temporal UTC, el origen (real o simulado) y un número de secuencia para detectar pérdidas. Los campos y los códigos K se especifican en la ICD (apartado 3.3).")
    E.P(doc, "La orden de límite lleva además el valor pedido, el motivo y la predicción que la provocó, que el conector copia en el registro de auditoría junto con el valor aplicado (REQ-0102).")
    E.H(doc, "6.4 Puertos y volúmenes", 2)
    E.T(doc, ["Recurso", "Detalle", "Acceso"],
        [["Puerto 1883", "Bus MQTT (mosquitto)", "Solo interfaz local, usuario y contraseña por servicio"],
         ["Puerto 8086", "Historian (influxdb)", "Solo interfaz local, token de acceso"],
         ["Puerto 8550", "Cuadro de mando (gd-ihm)", "Solo interfaz local, roles"],
         ["data/lago", "Ficheros JSONL diarios comprimidos", "Escribe solo el registrador"],
         ["data/influx y data/sqlite", "Historian, configuración, eventos y auditoría", "Escribe solo el registrador, salvo la configuración de la interfaz"],
         ["modelos", "Repositorio de versiones del modelo", "Lectura para el modelo, escritura en la calibración"],
         ["docs/maqueta", "Maqueta digital", "Solo lectura"],
         ["config/.env", "Credenciales del bus y del historian", "Fuera de git"]],
        [3.6, 6.2, 6.6], pie=pie("Puertos y volúmenes"), tam=8.5)

    # 7 Asignacion
    E.H(doc, "7. Asignación de requisitos")
    E.P(doc, "La matriz asigna cada requisito activo de la SRS a su componente, a la unidad de despliegue que lo cumple y a las decisiones de diseño que lo atienden.")
    dec_de = defaultdict(list)
    for d in A["decisiones"]:
        for q in d["requisitos"]:
            dec_de[q].append(d["id"])
    filas = [[r["id"], r["componente"], ", ".join(UD_DE[r["componente"]]), r["verificacion"], ", ".join(dec_de.get(r["id"], [])) or "—"] for r in REQS]
    E.T(doc, ["Requisito", "Comp.", "Unidad de despliegue", "V", "Decisiones"], filas, [2.4, 1.6, 6.0, 1.0, 5.4],
        pie=pie("Matriz de asignación de requisitos a componentes"), tam=8)

    # 8 Cambios
    E.H(doc, "8. Riesgos de diseño")
    E.T(doc, ["Riesgo", "Tratamiento"],
        [["Docker Desktop tarda en arrancar o falla", "El vigilante y el conector no dependen de Docker y el equipo queda siempre en configuración de fábrica"],
         ["La máquina virtual de WSL2 consume demasiada memoria", "Límites de memoria y CPU por contenedor y medida del consumo total con prueba_captura.py tras cada actualización (REQ-0110)"],
         ["Un puerto local ya está ocupado", "Puertos configurables en config/.env"],
         ["Una actualización de Windows o de Lenovo cambia una interfaz externa", "Códigos de coherencia, alertas y revalidación prevista en la maqueta"],
         ["La interfaz calienta el procesador", "La gráfica integrada comparte encapsulado con la CPU. Modo ligero del cuadro de mando (12 fotogramas por segundo) y potencia de la gráfica en el modelo v1.2 (D-09)"]],
        [6.4, 10.0], pie=pie("Riesgos de diseño"), tam=8.6)

    # 9 Notas
    E.H(doc, "9. Notas y acrónimos")
    E.T(doc, ["Acrónimo", "Significado"],
        [["SDD", "Documento de diseño del sistema (System Design Description)"],
         ["MQTT", "Protocolo ligero de publicación y suscripción"],
         ["QoS", "Nivel de garantía de entrega de un mensaje MQTT"],
         ["JSONL", "Fichero de texto con un objeto JSON por línea"],
         ["WSL2", "Subsistema de Windows para Linux, sobre el que se ejecuta Docker Desktop"],
         ["UD", "Unidad de despliegue"],
         ["HWCI", "Elemento de configuración hardware"]],
        [3.0, 13.4], pie=pie("Acrónimos"), tam=9)
    E.P(doc, "El resto de términos se definen en el glosario común del proyecto, en el anexo A del CONOPS.")
    E.bibliografia(doc, ["guia", "milstd498", "iso42010", "iso23247", "mqtt", "mosquitto", "influx", "docker", "nist80207", "react", "threejs"], "10. Bibliografía")
    doc.save(OUT)
    return OUT


if __name__ == "__main__":
    construir()
    E.TITULOS_PREVIOS[:] = [t for t in E.TITULOS if t[0] <= 2]
    construir({t: "00" for _, t in E.TITULOS})
    pag = E.paginas_de_titulos(OUT)
    print(construir(pag))
    print("Titulos sin pagina", [t for _, t in E.TITULOS if t not in pag])
