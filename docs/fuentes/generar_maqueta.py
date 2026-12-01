# Genera la figura del arbol y el documento de la maqueta digital a partir de docs/maqueta/maqueta_PC1.json
# (fuente unica). Reutiliza el estilo del CONOPS. Uso. python docs/fuentes/generar_maqueta.py
import json
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generar_conops as E  # noqa: E402

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.shared import Cm, Pt  # noqa: E402

DOCS = E.DOCS
JSON = DOCS / "maqueta" / "maqueta_PC1.json"
OUT = DOCS / "Maqueta_Digital_PC1_Caride_Alex.docx"
FIG = DOCS / "figuras" / "arbol_maqueta_PC1.png"

M = json.loads(JSON.read_text(encoding="utf-8"))
EL = {e["id"]: e for e in M["elementos"]}
PARAMS = json.loads(sorted((DOCS.parent / "modelos" / "MOD-001").glob("v*/params.json"))[-1].read_text(encoding="utf-8"))


def _glb():
    import struct
    b = (DOCS / "maqueta" / "maqueta_PC1.glb").read_bytes()
    g = json.loads(b[20:20 + struct.unpack("<I", b[12:16])[0]])
    return {"nodos": len(g["nodes"]), "piezas": sum(1 for n in g["nodes"] if n.get("name") in EL and n["name"] != "PC1")}


GLB = _glb()
hijos = {}
for e in M["elementos"]:
    hijos.setdefault(e["padre"], []).append(e["id"])


def clase(e):
    a, s = e["actuador"], e["sensor"]
    if a.startswith("sí"):
        return "real"
    if "simulado" in a:
        return "sim"
    if s.startswith("sí") or s == "parcial" or s.startswith("solo"):
        return "sensor"
    return "nada"


ESTILO = {
    "real": dict(fc="#" + E.NARANJA_CLARO, ec="#" + E.NARANJA, lw=2.0, ls="-"),
    "sim": dict(fc="#" + E.CIAN_CLARO, ec="#" + E.NARANJA, lw=1.6, ls="--"),
    "sensor": dict(fc="#" + E.CIAN_CLARO, ec="#" + E.CIAN_OSC, lw=1.3, ls="-"),
    "nada": dict(fc="#f1f5f9", ec="#94a3b8", lw=1.0, ls="-"),
}


# ---------------------------------------------------------------- figura del arbol
def figura_arbol(ruta):
    sistemas = hijos["PC1"]
    n = len(sistemas)
    W, H = 140, 92
    fig, ax = plt.subplots(figsize=(15, 9.6), dpi=200)
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    col = W / n
    bw = col - 2.0

    def caja(x, y, w, h, e, titulo_tam=7.6, cuerpo=None):
        st = ESTILO[clase(e)]
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.2,rounding_size=0.8",
                                    facecolor=st["fc"], edgecolor=st["ec"], linewidth=st["lw"], linestyle=st["ls"]))
        ax.text(x + w / 2, y + h - 0.9, e["id"], ha="center", va="top", fontsize=titulo_tam, weight="bold", color="#" + E.NAVY)
        nombre = "\n".join(textwrap.wrap(e["nombre"], 19, break_long_words=False))
        ax.text(x + w / 2, y + h - 3.6, nombre, ha="center", va="top", fontsize=6.4, color="#1e293b", linespacing=1.15)
        if cuerpo:
            ax.text(x + w / 2, y + 1.0, cuerpo, ha="center", va="bottom", fontsize=5.6, color="#" + E.CIAN_OSC,
                    style="italic", linespacing=1.2)

    # raiz
    raiz = EL["PC1"]
    rx, ry, rw, rh = W / 2 - 18, H - 11, 36, 8.5
    ax.add_patch(FancyBboxPatch((rx, ry), rw, rh, boxstyle="round,pad=0.3,rounding_size=1.0",
                                facecolor="#" + E.NAVY, edgecolor="#" + E.NAVY))
    ax.text(W / 2, ry + rh - 1.4, "PC1  ·  ACTIVO", ha="center", va="top", fontsize=10, weight="bold", color="#22d3ee")
    ax.text(W / 2, ry + 2.0, raiz["nombre"], ha="center", va="bottom", fontsize=8.5, color="white")
    ybus = ry - 3.5
    ax.plot([W / 2, W / 2], [ry, ybus], color="#" + E.NAVY, lw=1.2)
    ax.plot([col / 2, W - col / 2], [ybus, ybus], color="#" + E.NAVY, lw=1.2)

    ysis, hsis = ybus - 11, 8.5
    for i, sid in enumerate(sistemas):
        x = i * col + 1.0
        cx = x + bw / 2
        ax.plot([cx, cx], [ybus, ysis + hsis], color="#" + E.NAVY, lw=1.2)
        caja(x, ysis, bw, hsis, EL[sid], titulo_tam=8)
        y = ysis - 2.5
        xs = x + 0.9            # eje vertical del que cuelgan todos los equipos del sistema
        ult = None
        for eid in hijos.get(sid, []):
            e = EL[eid]
            comps = hijos.get(eid, [])
            h = 9.5
            cuerpo = None
            if eid == "PC1.CPU":
                cuerpo = "PCORE, ECORE,\nGPU y PCH"
                h = 13
            y -= h
            yc = y + h / 2
            ax.plot([xs, x + 2.4], [yc, yc], color="#94a3b8", lw=1.0)
            caja(x + 2.4, y, bw - 2.4, h, e, titulo_tam=7, cuerpo=cuerpo)
            ult = yc
            y -= 2.5
        if ult is not None:
            ax.plot([xs, xs], [ysis, ult], color="#94a3b8", lw=1.0)

    # leyenda
    ly = 2.2
    items = [("real", "actuador real"), ("sim", "actuador solo simulado"), ("sensor", "con sensor legible"), ("nada", "sin sensor")]
    for k, (c, t) in enumerate(items):
        st = ESTILO[c]
        x0 = 30 + k * 22
        ax.add_patch(FancyBboxPatch((x0, ly), 4, 2.4, boxstyle="round,pad=0.1,rounding_size=0.4",
                                    facecolor=st["fc"], edgecolor=st["ec"], linewidth=st["lw"], linestyle=st["ls"]))
        ax.text(x0 + 5.2, ly + 1.2, t, va="center", fontsize=7.5, color="#334155")
    fig.savefig(ruta, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- documento
E.ETIQUETAS.update({
    "sí": (E.VERDE_CLARO, "166534"), "sí (por núcleo)": (E.VERDE_CLARO, "166534"),
    "sí (sin temperatura)": (E.VERDE_CLARO, "166534"), "parcial": ("FEF9C3", "854D0E"),
    "solo carga": ("FEF9C3", "854D0E"), "no": ("F1F5F9", E.GRIS_TEXTO),
    "sí (real)": (E.NARANJA_CLARO, "9A3412"), "sí (real, límite del procesador)": (E.NARANJA_CLARO, "9A3412"),
    "solo simulado": (E.CIAN_CLARO, E.CIAN_OSC), "no (solo lectura de RPM)": ("F1F5F9", E.GRIS_TEXTO),
    "documentado por diseño": (E.VERDE_CLARO, "166534"), "supuesto": ("FEF9C3", "854D0E"),
})


def bloque_titulo(doc):
    t = E.tabla_base(doc, 1, [16.4], bordes=False)
    c = t.rows[0].cells[0]
    E.sombrear(c, E.NAVY)
    E.margen_celda(c, 260, 260, 360, 360)
    p = c.paragraphs[0]
    r = p.add_run("PROYECTO FINAL  ·  PASO 5 DEL MÉTODO")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(8.5), E.rgb("22D3EE")
    p.paragraph_format.space_after = Pt(6)
    p = c.add_paragraph()
    r = p.add_run("Maqueta digital del activo PC1")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(22), E.rgb(E.BLANCO)
    p.paragraph_format.space_after = Pt(2)
    p = c.add_paragraph()
    r = p.add_run("Gemelo digital de la gestión térmica de la CPU de un portátil bajo carga sostenida")
    r.font.size, r.font.color.rgb = Pt(11.5), E.rgb(E.BLANCO)
    p.paragraph_format.space_after = Pt(8)
    p = c.add_paragraph()
    r = p.add_run(f"Documento v0.2 (1 de diciembre de 2026) sobre la maqueta v{M['maqueta']['version']} del 18 de noviembre de 2026  ·  Alex Caride  ·  Empresa Inteligente y Gemelos Digitales, UIE")
    r.font.size, r.font.color.rgb = Pt(9), E.rgb("CBD5E1")
    p.paragraph_format.space_after = Pt(0)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def sensor_txt(e):
    return e["sensor"]


def construir():
    figura_arbol(FIG)
    doc = Document()
    E.estilo_base(doc)
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.3)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    E.cabecera_y_pie(sec, "Maqueta digital  ·  Activo PC1  ·  v0.2")
    bloque_titulo(doc)

    E.H(doc, "1. Objeto y alcance")
    E.P(doc, "El presente documento describe la maqueta digital del portátil que actúa como activo físico del gemelo, paso 5 del método de la guía. Siguiendo la guía, se construye primero la **estructura**, una descomposición jerárquica del activo con un identificador único por elemento, sus atributos, su documentación y sus tags, y después la geometría. El entregable principal son los ficheros, la estructura en formato abierto (docs/maqueta/maqueta_PC1.json, fuente única de la que se generan la figura y las tablas) y el modelo 3D en glTF 2.0 (docs/maqueta/maqueta_PC1.glb). Este documento los resume en unas pocas páginas, como orienta la tabla 7.1 de la guía, y deja la lista completa de elementos en el anexo A.")
    n_el = len(M["elementos"])
    n_sens = sum(1 for e in M["elementos"] if clase(e) in ("sensor", "real", "sim") and e["nivel"] != "sistema")
    n_tags = sum(len(e["tags"]) for e in M["elementos"])
    E.cifras(doc, [(str(n_el), "elementos identificados", E.NAVY),
                   (str(len(hijos["PC1"])), "sistemas", E.CIAN_OSC),
                   (str(n_sens), "elementos con sensor", E.CIAN_OSC),
                   (str(n_tags), "tags vinculados", E.NARANJA)])

    E.H(doc, "2. Estructura jerárquica")
    E.P(doc, "El activo se descompone en cuatro niveles, activo, sistema, equipo y componente. El identificador de cada elemento es a la vez el prefijo de sus tags, según la nomenclatura EQUIPO.magnitud.cualificador de la guía, así que la temperatura del SSD es el tag PC1.SSD1.temperature y pertenece sin ambigüedad al elemento PC1.SSD1. El color de cada caja indica qué puede hacer el gemelo con él. Solo el paquete del procesador y la gestión de energía de Windows admiten una acción real, que es la misma (el límite del estado máximo del procesador), y el ventilador 1 se lee y solo se actúa dentro del simulador.")
    doc.add_picture(str(FIG), width=Cm(15.5))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    E.caption(doc, "Figura 1. Árbol de la maqueta digital del activo PC1, coloreado según la instrumentación disponible")

    E.H(doc, "3. Equipos instrumentados y relaciones térmicas")
    E.P(doc, "Para los equipos con sensor o actuador se recogen los atributos que necesitan los modelos y el diagnóstico, en particular los límites de temperatura que declara cada fabricante, y la maqueta registra por dónde viaja el calor entre elementos. Cada relación se marca como documentada o como supuesta cuando no hay documentación pública, para no presentar como dato lo que es una hipótesis.")
    filas = []
    for eid in ("PC1.CPU", "PC1.RAM2", "PC1.SSD1", "PC1.FAN1", "PC1.BAT", "PC1.POWER"):
        e = EL[eid]
        at = "; ".join(f"{k.replace('_', ' ')} {v}" for k, v in e["atributos"].items() if k != "numero_serie")
        filas.append([eid, e["nombre"], at])
    E.T(doc, ["Identificador", "Equipo", "Atributos"], filas, [2.6, 3.6, 10.2], pie="Tabla 1. Atributos de los equipos instrumentados", tam=8)
    filas = [[r["desde"], r["hasta"], r["tipo"], r["estado"]] for r in M["relaciones_termicas"]]
    E.T(doc, ["Origen del calor", "Destino", "Mecanismo", "Estado"], filas, [3.4, 3.4, 5.2, 4.4],
        pie="Tabla 2. Relaciones térmicas entre elementos", tam=8)
    E.P(doc, "El procesador, la gráfica y el chipset comparten encapsulado y disipador, por eso el modelo térmico tiene un único chip con su difusor y sus aletas. El SSD y la memoria SODIMM disipan por el chasis y se usan como **señales secundarias** para vigilar el interior del equipo, no como entradas del modelo principal.")

    E.H(doc, "4. Gestión de la configuración")
    E.P(doc, "La guía distingue tres estados de la configuración. El **as-designed** es el conjunto de opciones que el fabricante ofrece para el modelo, en la ficha PSREF. El **as-built** es la configuración de esta unidad, registrada el 18 de noviembre de 2026. El **as-maintained** es el historial de cambios posteriores.")
    sn = EL["PC1"]["atributos"]["numero_serie"]
    asb = [["Equipo", f"Lenovo 83K1, número de serie {sn[:4]}···· (completo en el fichero JSON)"],
           ["BIOS y controlador embebido", f"BIOS {EL['PC1.SW.BIOS']['atributos']['version']} ({EL['PC1.SW.BIOS']['atributos']['fecha']}), firmware del controlador {EL['PC1.EC']['atributos']['firmware']}"],
           ["Memoria", "8 GB soldados Kingston y 8 GB SODIMM Micron, DDR5 a 4800"],
           ["Almacenamiento", f"Micron 1 TB, firmware {EL['PC1.SSD1']['atributos']['firmware']}, segunda ranura libre"],
           ["Batería", f"{EL['PC1.BAT']['atributos']['capacidad_plena']} de {EL['PC1.BAT']['atributos']['capacidad_diseno']}, {EL['PC1.BAT']['atributos']['ciclos']} ciclos"],
           ["Software de control", f"Windows {EL['PC1.SW.OS']['atributos']['version']}, Intel IPF {EL['PC1.SW.IPF']['atributos']['version']}, LibreHardwareMonitor {EL['PC1.SW.LHM']['atributos']['version']}, PawnIO {EL['PC1.SW.PAWNIO']['atributos']['version']}"],
           ["Límite del procesador", "100 % con cargador y con batería (valor de fábrica)"],
           ["Calibración de los sensores", "Sensores digitales internos con calibración de fábrica, resolución de 1 °C en el paquete. No admiten recalibración y su sesgo lo absorbe la temperatura de referencia del modelo"],
           ["Calibración del modelo", f"MOD-001 {PARAMS['version']} calibrado sobre esta unidad el {PARAMS['fecha']} (modelos/MOD-001), revalidación mensual y tras cada mantenimiento"]]
    E.T(doc, ["Aspecto", "Configuración as-built"], asb, [4.4, 12.0], pie="Tabla 3. Configuración as-built de la unidad", tam=8.4, fuente="lectura del equipo con WMI y LibreHardwareMonitor el 18/11/2026 y Lenovo (s. f.)")
    filas = [[h["fecha"] or "sin registro", h["elemento"], h["evento"]] for h in M["historial"]]
    E.T(doc, ["Fecha", "Elemento", "Evento"], filas, [2.6, 3.0, 10.8], pie="Tabla 4. Historial as-maintained", tam=8.4)
    E.P(doc, "No consta ninguna limpieza del disipador ni cambio de pasta térmica, y la primera marcará el punto de partida de la revalidación del modelo. El diagnóstico guarda una huella del fichero de la maqueta junto a la versión del modelo y avisa (DIA-MODELO, REQ-0085) si la configuración registrada cambia sin revalidar. La comparación automática con la configuración real del equipo queda como mejora.")

    E.H(doc, "5. Modelo 3D en glTF")
    E.P(doc, f"Lenovo no publica un modelo CAD de este portátil, así que el modelo 3D se construye por piezas simplificadas con las dimensiones de la ficha PSREF y la disposición interna real. Se dibuja en el cuadro de mando con three.js y se exporta en glTF 2.0 binario a docs/maqueta/maqueta_PC1.glb ({GLB['nodos']} nodos). Cada una de las {GLB['piezas']} piezas lleva como nombre el identificador de su elemento y, en sus datos extra, la lista de sus tags, de modo que cualquier visor glTF puede enlazarla con la maqueta y con el historian.")
    doc.add_picture(str(DOCS / "figuras" / "escena3d_general.png"), width=Cm(11.5))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    E.caption(doc, "Figura 2. Modelo 3D de la maqueta en el cuadro de mando, coloreado con la temperatura de cada pieza")

    E.H(doc, "6. Uso de la maqueta en los servicios")
    E.T(doc, ["Servicio", "Uso de la maqueta"],
        [["Cuadro de mando (UD-12)", "Lee la maqueta por GET /api/maqueta. Colorea cada pieza con la temperatura de sus tags, encuadra la cámara en la pieza pulsada por su identificador y muestra su ficha con atributos, sensor, señales en vivo, relaciones térmicas e historial"],
         ["Diagnóstico (UD-07)", "Huella de la maqueta frente a la versión del modelo, aviso DIA-MODELO si cambia la configuración sin revalidar (REQ-0085). Estado de la refrigeración en la ficha del disipador y de los ventiladores"],
         ["Modelo (UD-06)", "La estructura decide el modelo, un único chip para el procesador, la gráfica y el chipset (apartado 3)"],
         ["Sostenimiento", "El historial as-maintained marca el punto de partida de cada revalidación tras una limpieza, un cambio de pasta o una actualización de BIOS"]],
        [3.6, 12.8], pie="Tabla 5. Uso de la maqueta en los servicios del gemelo", tam=8.4)
    E.bibliografia(doc, ["guia", "iso23247", "gltf", "psref", "intel", "threejs"], "7. Bibliografía")

    E.H(doc, "Anexo A. Elementos de la maqueta")
    filas = []
    for e in M["elementos"]:
        tags = ", ".join(e["tags"]) if e["tags"] else ""
        filas.append([e["id"], e["nivel"].capitalize(), e["nombre"], sensor_txt(e), e["actuador"], tags])
    E.T(doc, ["Identificador", "Nivel", "Elemento", "Sensor", "Actuador", "Tags"], filas,
        [2.6, 2.3, 3.5, 2.0, 2.1, 3.9], pie="Tabla 6. Elementos de la maqueta con su instrumentación", tam=7.8)
    doc.save(OUT)
    return OUT


if __name__ == "__main__":
    print(construir())
