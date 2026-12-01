# Genera docs/CONOPS_Gemelo_Termico_Caride_Alex.docx y la figura OV-1.
# Normas de redaccion del proyecto. Impersonal, sin flechas, sin el caracter de dos puntos en el texto
# y letra legible. Para los documentos del proyecto final el alumno autoriza color y tablas elaboradas.
# Uso. python docs/fuentes/generar_conops.py (hace dos pasadas para calcular el indice con LibreOffice)
import re
import subprocess
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

DOCS = Path(__file__).resolve().parents[1]
FIG = DOCS / "figuras"
FIG.mkdir(exist_ok=True)
OUT = DOCS / "CONOPS_Gemelo_Termico_Caride_Alex.docx"
NEGRO = RGBColor(0, 0, 0)
FUENTE = "Calibri"
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"

# Paleta (azul noche y cian como el cuadro de mando, naranja para lo termico y las alertas)
NAVY = "0F172A"
AZUL = "1E3A5F"
CIAN = "0891B2"
CIAN_OSC = "0E7490"
CIAN_CLARO = "E0F2FE"
CIAN_MUY_CLARO = "F0F9FF"
NARANJA = "EA580C"
NARANJA_CLARO = "FFEDD5"
VERDE_CLARO = "DCFCE7"
ROJO_CLARO = "FEE2E2"
GRIS_LINEA = "CBD5E1"
GRIS_TEXTO = "64748B"
ZEBRA = "F8FAFC"
BLANCO = "FFFFFF"


def rgb(h):
    return RGBColor.from_string(h)


# ---------------------------------------------------------------- figura OV-1
def figura_ov1(ruta):
    fig, ax = plt.subplots(figsize=(12, 7.2), dpi=200)
    ax.set_xlim(0, 120)
    ax.set_ylim(0, 72)
    ax.axis("off")
    PASO = 2.7  # separacion entre lineas de texto dentro de una caja

    C_NAVY, C_CIAN, C_NAR = "#" + NAVY, "#" + CIAN_OSC, "#" + NARANJA

    def caja(x, y, w, h, titulo, lineas=(), grueso=1.3, fondo="white", borde=C_CIAN, color_tit=C_NAVY):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=1.0",
                                    linewidth=grueso, edgecolor=borde, facecolor=fondo))
        ax.text(x + w / 2, y + h - 1.6, titulo, ha="center", va="top", fontsize=8.8, weight="bold", color=color_tit)
        for i, t in enumerate(lineas):
            ax.text(x + w / 2, y + h - 5.4 - i * PASO, t, ha="center", va="top", fontsize=7.6, color="#1e293b")

    def linea(x1, y1, x2, y2, texto="", estilo="-", ancho=1.3):
        ax.plot([x1, x2], [y1, y2], color=C_NAVY, linewidth=ancho, linestyle=estilo)
        if texto:
            ax.text((x1 + x2) / 2, max(y1, y2) + 0.6, texto, ha="center", va="bottom", fontsize=7, style="italic", color=C_NAVY)

    # Activo fisico
    ax.add_patch(FancyBboxPatch((1, 9), 23, 52, boxstyle="round,pad=0.4,rounding_size=1.4",
                                linewidth=2.0, edgecolor=C_NAR, facecolor="#" + NARANJA_CLARO))
    ax.text(12.5, 60, "ACTIVO FÍSICO", ha="center", va="top", fontsize=9.5, weight="bold", color=C_NAR)
    ax.text(12.5, 56.8, "Portátil Lenovo IdeaPad Slim 3", ha="center", va="top", fontsize=7.6, color="#7c2d12")
    for yy, tit, lin in ((41, "Procesador", ["i7-13620H con gráfica", "UHD integrada"]),
                         (26, "Controlador embebido", ["2 ventiladores", "de 1900 a 5400 RPM"]),
                         (11, "Windows 11", ["gestión de energía y", "límite del procesador"])):
        caja(3, yy, 19, 11, tit, lin, borde=C_NAR, color_tit="#7c2d12")

    # Gemelo digital (fondo cian claro)
    ax.add_patch(FancyBboxPatch((29.5, 8.5), 73, 50.5, boxstyle="round,pad=0.4,rounding_size=1.4",
                                linewidth=1.0, edgecolor=C_CIAN, facecolor="#" + CIAN_MUY_CLARO, linestyle=":"))
    ax.text(66, 58.4, "GEMELO DIGITAL (en el propio portátil, sin nube)", ha="center", va="top", fontsize=9,
            weight="bold", color=C_CIAN)
    caja(32, 24, 18, 29, "Conector edge", ["proceso nativo", "con administrador", "", "LibreHardwareMonitor", "con PawnIO", "WMI de Lenovo", "powercfg"])
    caja(56, 40, 21, 13, "Plataforma de datos", ["series temporales", "marca UTC y V, Q, K"])
    caja(56, 17, 21, 19, "Modelos", ["térmico RC", "diagnóstico por reglas", "simulador del activo", "con ventilador virtual"])
    caja(83, 11, 17, 42, "Servicios", ["predicción a 30 y 60 s", "", "control del límite", "con histéresis", "", "alertas y", "recomendaciones", "", "qué pasaría si", "", "vigilancia del gemelo", "y vuelta a fábrica"])
    caja(105, 37, 14, 16, "Interfaz", ["cuadro de mando", "en Flet", "", "testigo de", "throttling"], fondo="#" + NAVY,
         borde=C_NAVY, color_tit="#22d3ee")
    for t in ax.texts[-5:]:
        t.set_color("white")
    caja(105, 11, 14, 22, "Actores", ["usuario", "administrador", "y operador", "", "evaluador", "observador"],
         fondo="#f1f5f9", borde=C_NAVY)

    # Flujo de datos del activo al gemelo (linea continua)
    linea(22, 46.5, 32, 46.5, "telemetría 1 s")
    linea(22, 31.5, 32, 31.5, "RPM")
    linea(50, 46.5, 56, 46.5)
    linea(66.5, 40, 66.5, 36)
    linea(77, 46.5, 83, 46.5)
    linea(77, 26.5, 83, 26.5)
    linea(100, 45, 105, 45)
    linea(112, 37, 112, 33)
    # Lazo de retorno real (linea discontinua)
    ax.plot([91.5, 91.5, 41, 41], [11, 3.5, 3.5, 24], color=C_NAR, linewidth=2.0, linestyle="--")
    ax.plot([41, 22], [16.5, 16.5], color=C_NAR, linewidth=2.0, linestyle="--")
    ax.text(31.5, 17.1, "límite", ha="center", va="bottom", fontsize=7, style="italic", color=C_NAR)
    ax.text(66, 4.1, "lazo de retorno real, límite del procesador (única escritura)", ha="center", va="bottom",
            fontsize=7.8, weight="bold", color=C_NAR)
    ax.text(66.5, 15.6, "el ventilador solo se actúa en simulación", ha="center", va="top", fontsize=7, style="italic",
            color=C_CIAN)

    ax.text(60, 70.5, "Vista operativa de alto nivel (OV-1) del gemelo digital térmico", ha="center", va="top",
            fontsize=11, weight="bold", color=C_NAVY)
    ax.text(60, 67.2, "Línea continua azul, flujo de datos del activo al gemelo. Línea discontinua naranja, acción del gemelo sobre el activo.",
            ha="center", va="top", fontsize=8, color="#334155")
    fig.savefig(ruta, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- utilidades docx
TITULOS = []  # (nivel, texto) en orden, para el indice


def set_font(rpr_owner_style, nombre=FUENTE):
    rpr = rpr_owner_style.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), nombre)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]


def borde_parrafo(par_format_owner, lado="bottom", color=CIAN, sz=12, space=4):
    ppr = par_format_owner.get_or_add_pPr()
    for b in ppr.findall(qn("w:pBdr")):
        ppr.remove(b)
    bdr = OxmlElement("w:pBdr")
    e = OxmlElement(f"w:{lado}")
    e.set(qn("w:val"), "single")
    e.set(qn("w:sz"), str(sz))
    e.set(qn("w:space"), str(space))
    e.set(qn("w:color"), color)
    bdr.append(e)
    ppr.append(bdr)


def estilo_base(doc):
    st = doc.styles["Normal"]
    st.font.name = FUENTE
    st.font.size = Pt(11)
    st.font.color.rgb = rgb("1E293B")
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FUENTE)
    st.paragraph_format.space_after = Pt(6)
    st.paragraph_format.line_spacing = 1.15
    estilos = (("Title", 24, NAVY), ("Heading 1", 16, NAVY), ("Heading 2", 12.5, CIAN_OSC), ("Heading 3", 11.5, AZUL))
    for nombre, tam, color in estilos:
        s = doc.styles[nombre]
        s.font.name = FUENTE
        s.font.size = Pt(tam)
        s.font.bold = True
        s.font.italic = False
        s.font.color.rgb = rgb(color)
        set_font(s)
        s.paragraph_format.space_before = Pt(18 if nombre == "Heading 1" else 12)
        s.paragraph_format.space_after = Pt(8 if nombre == "Heading 1" else 5)
        s.paragraph_format.keep_with_next = True
        ppr = s.element.get_or_add_pPr()
        for b in ppr.findall(qn("w:pBdr")):
            ppr.remove(b)
    borde_parrafo(doc.styles["Heading 1"].element, color=CIAN, sz=12, space=4)
    for nombre in ("List Bullet", "List Number"):
        doc.styles[nombre].font.name = FUENTE
        doc.styles[nombre].font.size = Pt(11)


def runs(p, texto, color_negrita=None):
    """Admite negrita con **texto**."""
    partes = texto.split("**")
    for i, t in enumerate(partes):
        if t:
            r = p.add_run(t)
            r.bold = (i % 2 == 1)
            if r.bold and color_negrita:
                r.font.color.rgb = rgb(color_negrita)
    return p


def P(doc, texto, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    p = doc.add_paragraph()
    p.alignment = align
    return runs(p, texto, color_negrita=NAVY)


def B(doc, items, estilo="List Bullet"):
    for t in items:
        p = doc.add_paragraph(style=estilo)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(4)
        runs(p, t, color_negrita=NAVY)


def H(doc, texto, nivel=1):
    TITULOS.append((nivel, texto))
    return doc.add_heading(texto, level=nivel)


def sombrear(celda, color):
    tcPr = celda._tc.get_or_add_tcPr()
    for e in tcPr.findall(qn("w:shd")):
        tcPr.remove(e)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tcPr.append(shd)


def bordes_celda(celda, **lados):
    """lados como top=(sz, color) o top=None para quitarlo."""
    tcPr = celda._tc.get_or_add_tcPr()
    for e in tcPr.findall(qn("w:tcBorders")):
        tcPr.remove(e)
    b = OxmlElement("w:tcBorders")
    for lado in ("top", "left", "bottom", "right"):
        v = lados.get(lado, None)
        e = OxmlElement(f"w:{lado}")
        if v is None:
            e.set(qn("w:val"), "nil")
        else:
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), str(v[0]))
            e.set(qn("w:space"), "0")
            e.set(qn("w:color"), v[1])
        b.append(e)
    tcPr.append(b)


def margen_celda(celda, arriba=70, abajo=70, izq=110, der=110):
    tcPr = celda._tc.get_or_add_tcPr()
    m = OxmlElement("w:tcMar")
    for lado, v in (("top", arriba), ("left", izq), ("bottom", abajo), ("right", der)):
        e = OxmlElement(f"w:{lado}")
        e.set(qn("w:w"), str(v))
        e.set(qn("w:type"), "dxa")
        m.append(e)
    tcPr.append(m)


def tabla_base(doc, ncols, anchos_cm, bordes=True):
    t = doc.add_table(rows=1, cols=ncols)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    tblPr = t._tbl.tblPr
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    tblPr.append(lay)
    tw = tblPr.find(qn("w:tblW"))
    if tw is None:
        tw = OxmlElement("w:tblW")
        tblPr.append(tw)
    tw.set(qn("w:type"), "dxa")
    tw.set(qn("w:w"), str(int(sum(anchos_cm) * 567)))
    tb = OxmlElement("w:tblBorders")
    for lado in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{lado}")
        if bordes and lado in ("top", "bottom"):
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), "8")
            e.set(qn("w:color"), NAVY)
        elif bordes and lado == "insideH":
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), "4")
            e.set(qn("w:color"), GRIS_LINEA)
        else:
            e.set(qn("w:val"), "nil")
        tb.append(e)
    tblPr.append(tb)
    for gc, w in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), anchos_cm):
        gc.set(qn("w:w"), str(int(w * 567)))
    for col, w in zip(t.columns, anchos_cm):
        col.width = Cm(w)
    return t


# Celdas cuyo texto recibe un color de fondo semantico
ETIQUETAS = {
    "Imprescindible": (NARANJA_CLARO, "9A3412"),
    "Deseable": (CIAN_CLARO, CIAN_OSC),
    "Legible": (VERDE_CLARO, "166534"),
    "Controlable y validado": (VERDE_CLARO, "166534"),
    "No legible": (ROJO_CLARO, "991B1B"),
    "No controlable": (ROJO_CLARO, "991B1B"),
    "Escritura (lista blanca)": (NARANJA_CLARO, "9A3412"),
}


FUENTE_DEFECTO = ["elaboración propia"]   # cada generador puede cambiarla (rúbrica A9, figuras y tablas con fuente)


def caption(doc, texto, fuente=None):
    """Leyenda numerada con su fuente, como en la guía pero sin dos puntos."""
    fuente = fuente or FUENTE_DEFECTO[0]
    if "Fuente" not in texto:
        texto = f"{texto.rstrip('.')}. Fuente, {fuente}."
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(10)
    r = p.add_run(texto)
    r.italic = True
    r.font.size = Pt(9)
    r.font.color.rgb = rgb(GRIS_TEXTO)


def T(doc, cabecera, filas, anchos_cm, pie=None, tam=9.5, primera_negrita=True, fuente=None):
    t = tabla_base(doc, len(cabecera), anchos_cm)
    for i, (c, w) in enumerate(zip(cabecera, anchos_cm)):
        cel = t.rows[0].cells[i]
        cel.width = Cm(w)
        cel.text = ""
        r = cel.paragraphs[0].add_run(c)
        r.bold = True
        r.font.size = Pt(tam)
        r.font.color.rgb = rgb(BLANCO)
        sombrear(cel, NAVY)
    trPr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    trPr.append(th)
    for n, fila in enumerate(filas):
        celdas = t.add_row().cells
        for i, (v, w) in enumerate(zip(fila, anchos_cm)):
            celdas[i].width = Cm(w)
            celdas[i].text = ""
            par = celdas[i].paragraphs[0]
            limpio = str(v).replace("**", "")
            if limpio in ETIQUETAS:
                fondo, color = ETIQUETAS[limpio]
                r = par.add_run(limpio)
                r.bold = True
                r.font.color.rgb = rgb(color)
                sombrear(celdas[i], fondo)
            else:
                runs(par, str(v), color_negrita=NAVY)
                if n % 2 == 1:
                    sombrear(celdas[i], ZEBRA)
                if i == 0 and primera_negrita:
                    for r in par.runs:
                        r.bold = True
                        r.font.color.rgb = rgb(NAVY)
            for r in par.runs:
                r.font.size = Pt(tam)
    for fila in t.rows:
        cs = OxmlElement("w:cantSplit")  # una fila nunca se parte entre dos paginas
        cs.set(qn("w:val"), "true")
        fila._tr.get_or_add_trPr().append(cs)
        for c in fila.cells:
            margen_celda(c, 55, 55, 100, 100)
            for par in c.paragraphs:
                par.paragraph_format.space_after = Pt(0)
                par.paragraph_format.line_spacing = 1.05
    if pie:
        caption(doc, pie, fuente)
    else:
        doc.add_paragraph()
    return t


# Bibliografía común (formato APA 7, adaptado sin dos puntos en los títulos). Cada documento cita su subconjunto.
REFERENCIAS = {
    "guia": "Asignatura de Gemelos Digitales. (2026). Guía para la construcción de un gemelo digital [documento docente]. UIE.",
    "grieves": "Grieves, M. (2014). Digital twin. Manufacturing excellence through virtual factory replication [white paper]. Florida Institute of Technology.",
    "kritzinger": "Kritzinger, W., Karner, M., Traar, G., Henjes, J. y Sihn, W. (2018). Digital twin in manufacturing. A categorical literature review and classification. IFAC-PapersOnLine, 51(11), 1016-1022.",
    "tao": "Tao, F., Zhang, H., Liu, A. y Nee, A. Y. C. (2019). Digital twin in industry. State-of-the-art. IEEE Transactions on Industrial Informatics, 15(4), 2405-2415.",
    "rasheed": "Rasheed, A., San, O. y Kvamsdal, T. (2020). Digital twin. Values, challenges and enablers from a modeling perspective. IEEE Access, 8, 21980-22012.",
    "dtc": "Digital Twin Consortium. (2020). Definition of a digital twin. https://www.digitaltwinconsortium.org",
    "iso23247": "International Organization for Standardization. (2021). ISO 23247, Automation systems and integration. Digital twin framework for manufacturing (partes 1 a 4). ISO.",
    "milstd498": "U.S. Department of Defense. (1994). MIL-STD-498, Software development and documentation. Data item descriptions for SSS, SSDD, SRS and IRS.",
    "iso29148": "ISO/IEC/IEEE. (2018). ISO/IEC/IEEE 29148, Systems and software engineering. Life cycle processes. Requirements engineering. ISO.",
    "iso42010": "ISO/IEC/IEEE. (2011). ISO/IEC/IEEE 42010, Systems and software engineering. Architecture description. ISO.",
    "ieee1012": "IEEE. (2016). IEEE 1012-2016, Standard for system, software, and hardware verification and validation. IEEE.",
    "nist80207": "Rose, S., Borchert, O., Mitchell, S. y Connelly, S. (2020). Zero trust architecture (NIST Special Publication 800-207). National Institute of Standards and Technology.",
    "iso8601": "International Organization for Standardization. (2019). ISO 8601-1, Date and time. Representations for information interchange. Part 1, Basic rules. ISO.",
    "mqtt": "OASIS. (2014). MQTT version 3.1.1 (OASIS Standard). https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/mqtt-v3.1.1.html",
    "mosquitto": "Light, R. A. (2017). Mosquitto. Server and client implementation of the MQTT protocol. Journal of Open Source Software, 2(13), 265.",
    "influx": "InfluxData. (s. f.). InfluxDB OSS v2 documentation. https://docs.influxdata.com/influxdb/v2/",
    "docker": "Docker Inc. (s. f.). Docker Compose documentation. https://docs.docker.com/compose/",
    "lhm": "LibreHardwareMonitor. (s. f.). LibreHardwareMonitor, versión 0.9.6 [software]. https://github.com/LibreHardwareMonitor/LibreHardwareMonitor",
    "powrprof": "Microsoft. (s. f.). PowerWriteACValueIndex function (powersetting.h). Win32 API documentation. https://learn.microsoft.com/windows/win32/api/powersetting/nf-powersetting-powerwriteacvalueindex",
    "ecoqos": "Microsoft. (s. f.). SetProcessInformation function (processthreadsapi.h). Win32 API documentation. https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessinformation",
    "intel": "Intel Corporation. (2023). Intel Core i7-13620H processor, especificaciones del producto. https://www.intel.com/content/www/us/en/products/sku/232130.html",
    "psref": "Lenovo. (s. f.). IdeaPad Slim 3 15IRH10, platform specifications (PSREF). https://psref.lenovo.com/syspool/Sys/PDF/IdeaPad/IdeaPad_Slim_3_15IRH10/IdeaPad_Slim_3_15IRH10_Spec.PDF",
    "kalman": "Kalman, R. E. (1960). A new approach to linear filtering and prediction problems. Journal of Basic Engineering, 82(1), 35-45.",
    "incropera": "Incropera, F. P., DeWitt, D. P., Bergman, T. L. y Lavine, A. S. (2007). Fundamentals of heat and mass transfer (6.ª ed.). Wiley.",
    "scipy": "Virtanen, P., Gommers, R., Oliphant, T. E. et al. (2020). SciPy 1.0. Fundamental algorithms for scientific computing in Python. Nature Methods, 17, 261-272.",
    "hyndman": "Hyndman, R. J. y Athanasopoulos, G. (2021). Forecasting. Principles and practice (3.ª ed.). OTexts. https://otexts.com/fpp3/",
    "gltf": "Khronos Group. (2017). glTF 2.0 specification. https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html",
    "threejs": "three.js authors. (s. f.). three.js, versión r170 [software]. https://threejs.org",
    "react": "Meta Platforms. (s. f.). React, versión 18.3.1 [software]. https://react.dev",
    "fmi": "Modelica Association. (2022). Functional Mock-up Interface specification, version 3.0. https://fmi-standard.org",
}


GLOSARIO_EXTRA = [
    ["Clases de núcleo", "Grupos de núcleos del procesador híbrido (rendimiento y eficiencia). Windows guarda un estado máximo para cada clase y el gemelo escribe las tres"],
    ["Estado máximo del procesador", "Porcentaje máximo de rendimiento que fija el plan de energía de Windows. Es el actuador real del gemelo"],
    ["Freno térmico", "Reducción de la frecuencia que aplica el firmware cuando el paquete llega a unos 94 °C en este equipo. Es el evento de throttling que se quiere evitar"],
    ["Gemelo digital", "Réplica digital de un activo con flujo de datos automático en los dos sentidos, del activo al gemelo y del gemelo al activo"],
    ["Historian", "Base de datos de series temporales con el histórico de las señales, InfluxDB en este proyecto"],
    ["Lago de datos", "Repositorio con todos los mensajes tal como llegan, antes de cualquier procesamiento, en ficheros JSONL diarios"],
    ["Latido", "Mensaje periódico con el que cada servicio indica que sigue vivo. Su ausencia dispara la vuelta a fábrica o una alerta"],
    ["Lista blanca", "Conjunto cerrado de valores que un componente puede escribir en el activo, del 60 al 100 % para el límite del procesador"],
    ["MAE", "Error absoluto medio, métrica con la que se valida la predicción a 30 s"],
    ["Observador de Kalman", "Filtro que combina el modelo y la medida para estimar lo que no se mide, aquí los nodos internos y el desvío del ambiente"],
    ["Persistencia", "Predicción ingenua que supone que la temperatura futura será igual a la actual. Es la referencia que el modelo debe mejorar"],
    ["PL1 y turbo", "Límite de potencia sostenida de la plataforma (25 W) y periodo inicial de una carga en que se permite superarlo, hasta 47 W"],
    ["Sombra digital", "Réplica digital con flujo de datos automático solo en el sentido del activo al gemelo"],
    ["Tag", "Señal identificada de forma única con valor (V), calidad (Q), coherencia (K) y marca temporal UTC"],
    ["Última voluntad", "Mensaje que el bus MQTT publica en nombre de un cliente que se desconecta sin despedirse"],
    ["Vigilante", "Proceso independiente, con la cuenta SYSTEM, que devuelve el límite al 100 % si el gemelo deja de funcionar"],
]


def bibliografia(doc, claves, titulo="Bibliografía", nivel=1):
    """Lista de referencias en orden alfabético con sangría francesa."""
    H(doc, titulo, nivel)
    for clave in sorted(claves, key=lambda c: REFERENCIAS[c].lower()):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(1.0)
        p.paragraph_format.first_line_indent = Cm(-1.0)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(REFERENCIAS[clave])
        r.font.size = Pt(9.5)


def recuadro(doc, titulo, texto, color=CIAN, fondo=CIAN_MUY_CLARO, ancho=16.4):
    """Recuadro destacado con barra lateral de color."""
    t = tabla_base(doc, 1, [ancho], bordes=False)
    c = t.rows[0].cells[0]
    cs = OxmlElement("w:cantSplit")  # el recuadro nunca se parte entre dos paginas
    cs.set(qn("w:val"), "true")
    t.rows[0]._tr.get_or_add_trPr().append(cs)
    sombrear(c, fondo)
    bordes_celda(c, left=(36, color))
    margen_celda(c, 120, 120, 220, 200)
    p = c.paragraphs[0]
    r = p.add_run(titulo.upper())
    r.bold = True
    r.font.size = Pt(9)
    r.font.color.rgb = rgb(color)
    p.paragraph_format.space_after = Pt(2)
    p2 = c.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    runs(p2, texto, color_negrita=NAVY)
    p2.paragraph_format.space_after = Pt(0)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def cifras(doc, items, ancho=16.4):
    """Fila de cifras clave, cada una con un numero grande y una etiqueta."""
    n = len(items)
    t = tabla_base(doc, n, [ancho / n] * n, bordes=False)
    for c, (valor, etiqueta, color) in zip(t.rows[0].cells, items):
        sombrear(c, CIAN_MUY_CLARO)
        bordes_celda(c, top=(24, color))
        margen_celda(c, 120, 120, 80, 80)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(valor)
        r.bold = True
        r.font.size = Pt(18)
        r.font.color.rgb = rgb(color)
        p.paragraph_format.space_after = Pt(0)
        p2 = c.add_paragraph()
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r2 = p2.add_run(etiqueta)
        r2.font.size = Pt(8.5)
        r2.font.color.rgb = rgb(GRIS_TEXTO)
        p2.paragraph_format.space_after = Pt(0)
    # separacion entre celdas
    tblPr = t._tbl.tblPr
    sp = OxmlElement("w:tblCellSpacing")
    sp.set(qn("w:w"), "60")
    sp.set(qn("w:type"), "dxa")
    tblPr.append(sp)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def campo(run, instr):
    for tipo, txt in (("begin", None), (None, instr), ("separate", None), (None, "1"), ("end", None)):
        if tipo:
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), tipo)
            run._r.append(e)
        elif txt == instr:
            e = OxmlElement("w:instrText")
            e.set(qn("xml:space"), "preserve")
            e.text = f" {instr} "
            run._r.append(e)
        else:
            e = OxmlElement("w:t")
            e.text = txt
            run._r.append(e)


def cabecera_y_pie(seccion, texto="CONOPS  ·  Gemelo digital térmico  ·  v0.8", portada=True):
    seccion.different_first_page_header_footer = portada
    hp = seccion.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = hp.add_run(texto)
    r.font.size = Pt(8.5)
    r.font.color.rgb = rgb(GRIS_TEXTO)
    borde_parrafo(hp._p, color=GRIS_LINEA, sz=4, space=4)
    fp = seccion.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for txt, instr in (("Página ", "PAGE"), (" de ", "NUMPAGES")):
        r = fp.add_run(txt)
        r.font.size = Pt(8.5)
        r.font.color.rgb = rgb(GRIS_TEXTO)
        r = fp.add_run()
        r.font.size = Pt(8.5)
        r.font.color.rgb = rgb(NAVY)
        r.bold = True
        campo(r, instr)


def indice(doc, paginas):
    """Indice con relleno de puntos. Se envuelve en un campo TOC para que Word pueda actualizarlo."""
    entradas = [(n, t) for n, t in TITULOS_PREVIOS]
    for k, (nivel, texto) in enumerate(entradas):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(1 if nivel == 2 else 2)
        p.paragraph_format.space_before = Pt(0 if nivel == 2 else 3)
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.left_indent = Cm(0 if nivel == 1 else 0.7)
        p.paragraph_format.tab_stops.add_tab_stop(Cm(16.4), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        if k == 0:
            r0 = p.add_run()
            for tipo, txt in (("begin", None), (None, 'TOC \\o "1-2" \\h \\z \\u'), ("separate", None)):
                if tipo:
                    e = OxmlElement("w:fldChar")
                    e.set(qn("w:fldCharType"), tipo)
                else:
                    e = OxmlElement("w:instrText")
                    e.set(qn("xml:space"), "preserve")
                    e.text = txt
                r0._r.append(e)
        r = p.add_run(f"{texto}\t{paginas.get(texto, '')}")
        r.font.size = Pt(11 if nivel == 1 else 10)
        if nivel == 1:
            r.bold = True
            r.font.color.rgb = rgb(NAVY)
        if k == len(entradas) - 1:
            r2 = p.add_run()
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), "end")
            r2._r.append(e)


TITULOS_PREVIOS = []


# ---------------------------------------------------------------- documento
def barra_termica(ruta):
    """Franja con degradado de temperatura (frio cian, caliente naranja) para la portada."""
    import numpy as np
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("termico", ["#" + CIAN_OSC, "#22d3ee", "#fbbf24", "#" + NARANJA, "#b91c1c"])
    fig = plt.figure(figsize=(8, 0.18), dpi=300)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(np.linspace(0, 1, 512)[None, :], aspect="auto", cmap=cmap)
    ax.axis("off")
    fig.savefig(ruta, facecolor="white")
    plt.close(fig)


def portada(doc, barra, titulo="Concepto de operación", sigla="CONOPS",
            lema="Predice la temperatura a 30 y 60 segundos y limita el procesador antes del throttling",
            version="0.7, 26 de noviembre de 2026", paso="1 de 9, propósito y casos de uso"):
    for _ in range(2):
        doc.add_paragraph()
    t = tabla_base(doc, 1, [16.4], bordes=False)
    c = t.rows[0].cells[0]
    sombrear(c, NAVY)
    margen_celda(c, 500, 520, 480, 480)
    tr = t.rows[0]._tr.get_or_add_trPr()
    h = OxmlElement("w:trHeight")
    h.set(qn("w:val"), str(int(9.5 * 567)))
    h.set(qn("w:hRule"), "atLeast")
    tr.append(h)

    def linea(texto, tam, color, negrita=False, antes=0, despues=4, espaciado=None):
        p = c.paragraphs[0] if not c.paragraphs[0].text and len(c.paragraphs) == 1 and antes == -1 else c.add_paragraph()
        p.paragraph_format.space_before = Pt(max(antes, 0))
        p.paragraph_format.space_after = Pt(despues)
        r = p.add_run(texto)
        r.font.size = Pt(tam)
        r.font.color.rgb = rgb(color)
        r.bold = negrita
        if espaciado:
            rpr = r._r.get_or_add_rPr()
            sp = OxmlElement("w:spacing")
            sp.set(qn("w:val"), str(espaciado))
            rpr.append(sp)
        return p

    linea("PROYECTO FINAL  ·  EMPRESA INTELIGENTE Y GEMELOS DIGITALES", 9, "22D3EE", True, antes=-1, despues=40, espaciado=30)
    linea(titulo, 30, BLANCO, True, despues=0)
    linea(sigla, 22, "22D3EE", True, despues=26, espaciado=60)
    linea("Gemelo digital de la gestión térmica de la CPU", 15, BLANCO, False, despues=0)
    linea("de un portátil bajo carga sostenida", 15, BLANCO, False, despues=34)
    linea(lema, 10.5, "CBD5E1", False, despues=0)

    # franja termica, una fila de celdas con el degradado de temperatura (frio cian, caliente rojo)
    sep = doc.add_paragraph()
    sep.paragraph_format.space_after = Pt(0)
    sep.paragraph_format.line_spacing = Pt(1)
    sep.add_run(" ").font.size = Pt(1)
    from matplotlib.colors import LinearSegmentedColormap, to_hex
    cmap = LinearSegmentedColormap.from_list("termico", ["#" + CIAN_OSC, "#22d3ee", "#fbbf24", "#" + NARANJA, "#b91c1c"])
    n = 40
    tg = tabla_base(doc, n, [16.4 / n] * n, bordes=False)
    trp = tg.rows[0]._tr.get_or_add_trPr()
    hh = OxmlElement("w:trHeight")
    hh.set(qn("w:val"), "160")
    hh.set(qn("w:hRule"), "exact")
    trp.append(hh)
    for k, cc in enumerate(tg.rows[0].cells):
        sombrear(cc, to_hex(cmap(k / (n - 1)))[1:].upper())
        margen_celda(cc, 0, 0, 0, 0)
        pc = cc.paragraphs[0]
        pc.paragraph_format.space_after = Pt(0)
        pc.add_run(" ").font.size = Pt(1)
    doc.add_paragraph()

    datos = [("Asignatura", "Empresa Inteligente y Gemelos Digitales"),
             ("Universidad", "Universidad Internacional de Empresa (UIE)"),
             ("Curso", "4.º curso, 2026-2027"),
             ("Profesor", "Rubén Ferreiroa"),
             ("Alumno", "Alex Caride"),
             ("Versión", version),
             ("Paso del método", paso)]
    t = tabla_base(doc, 2, [4.4, 12.0], bordes=False)
    for k, (eti, val) in enumerate(datos):
        celdas = t.rows[0].cells if k == 0 else t.add_row().cells
        for cc in celdas:
            bordes_celda(cc, bottom=(4, GRIS_LINEA))
            margen_celda(cc, 70, 70, 60, 60)
        r = celdas[0].paragraphs[0].add_run(eti.upper())
        r.bold = True
        r.font.size = Pt(8.5)
        r.font.color.rgb = rgb(CIAN_OSC)
        r = celdas[1].paragraphs[0].add_run(val)
        r.font.size = Pt(11)
        r.font.color.rgb = rgb(NAVY)
        for cc in celdas:
            cc.paragraphs[0].paragraph_format.space_after = Pt(0)
    doc.add_page_break()


def construir(paginas=None):
    ov1 = FIG / "OV1_gemelo_termico.png"
    barra = FIG / "barra_termica.png"
    figura_ov1(ov1)
    barra_termica(barra)
    TITULOS.clear()

    doc = Document()
    estilo_base(doc)
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.3)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    cabecera_y_pie(sec)

    portada(doc, barra)

    # Control de versiones e indice
    p = doc.add_paragraph()
    r = p.add_run("Control de versiones")
    r.bold = True
    r.font.size = Pt(13)
    r.font.color.rgb = rgb(NAVY)
    T(doc, ["Versión", "Fecha", "Cambios"],
      [["0.1", "11/11/2026", "Primera versión tras la Fase 0. El actuador pasa a ser el límite del procesador y se añade un simulador."],
       ["0.2", "18/11/2026", "Señales del SSD, de la memoria SODIMM y de la batería a partir de la maqueta digital v0.1."],
       ["0.3", "18/11/2026", "Valores del estudio por simulación (SRS v0.2), objetivo de 90 °C, mínimo del 60 %, política con batería."],
       ["0.4", "18/11/2026", "Ensayo de carga larga, margen de 2 °C, pérdida admisible del 20 % y error comparado en transitorios."],
       ["0.5", "22/11/2026", "R-01 revisado, con una carga intensa el turbo lleva el chip a 94-95 °C y el gemelo sí tiene que actuar."],
       ["0.6", "24/11/2026", "Evento de throttling a 94 °C o más, donde actúa el freno del firmware (SRS v0.6)."],
       ["0.7", "26/11/2026", "Tabla de escalones 100, 99, 90, 80, 70 y 60 %, actuación por el pico a 30 s y tendencia de la refrigeración (SRS v0.8)."],
       ["0.8", "01/12/2026", "Revisión con la rúbrica. Lazo de retorno y madurez explícitos, contraste con el profesor, glosario común, fuentes, bibliografía y cuerpo de 10 páginas como mucho (se quitan el catálogo de señales y la arquitectura, que están en la ICD y el SDD). SRS v0.9."]],
      [1.6, 2.2, 12.6], tam=8.6)
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    r = p.add_run("Índice")
    r.bold = True
    r.font.size = Pt(13)
    r.font.color.rgb = rgb(NAVY)
    borde_parrafo(p._p, color=CIAN, sz=12, space=4)
    indice(doc, paginas or {})
    doc.add_page_break()

    # 1 Introduccion
    H(doc, "1. Introducción y objeto")
    P(doc, "El presente documento describe el concepto de operación del gemelo digital del sistema térmico de un ordenador portátil con Windows sometido a carga sostenida (juego, renderizado o compilación). Está escrito desde el punto de vista de quien usa el equipo y no desde el de quien programa el gemelo, y constituye el primer entregable del método de nueve pasos de la guía de construcción de la asignatura.")
    P(doc, "La necesidad nace de un fenómeno conocido en los portátiles. Cuando la temperatura del procesador se acerca a su límite de fábrica, el firmware reduce la frecuencia de forma brusca para protegerse (thermal throttling), lo que se traduce en tirones, caídas de rendimiento y un ventilador que sube y baja de golpe. La protección de fábrica es reactiva, porque solo actúa cuando el límite ya se ha alcanzado.")
    P(doc, "El gemelo digital propuesto lee en tiempo real la telemetría que el propio equipo ya expone, **predice** con un modelo térmico la temperatura de los próximos 30 a 60 segundos y, si prevé que se va a superar la temperatura objetivo, **actúa de forma automática y anticipada** limitando ligeramente la potencia del procesador. El objetivo es sustituir los recortes bruscos del firmware por una limitación pequeña, suave y prevista, perdiendo el mínimo rendimiento posible.")
    P(doc, "Dos rasgos distinguen este sistema de un simple monitor de temperaturas. El primero es que el modelo predice la temperatura futura en lugar de reaccionar a un umbral. El segundo es que el bucle se cierra de forma automática sobre el activo físico real, sin que medie una persona, lo que sitúa al sistema en el nivel 4 (prescriptivo) de la escala de madurez de la guía.")
    P(doc, "**Lazo de retorno, gemelo y no sombra.** Se decide de forma explícita que el flujo de datos sea bidireccional y automático. Una sombra digital solo copiaría el estado del activo en el gemelo y dejaría la decisión a una persona, que no puede reaccionar en los 20 s que tarda el turbo en llevar el chip al freno térmico. Por eso el gemelo escribe sobre el activo, aunque solo una magnitud (el estado máximo del procesador), dentro de una lista blanca del 60 al 100 % y con un vigilante independiente que restituye el valor de fábrica si algo falla. El modo recomendación, en el que el gemelo propone y no actúa, se conserva como modo de operación y para las pruebas.")
    P(doc, "**Nivel de madurez objetivo.** El objetivo es el nivel 4, prescriptivo, con el gemelo ejecutando la acción. El nivel 5, autónomo, queda fuera porque exigiría aprendizaje continuo y coordinación entre varios gemelos. El modelo se adapta en funcionamiento a la temperatura ambiente efectiva con un observador, pero sus parámetros se recalibran fuera de línea y con revisión humana.")
    P(doc, "**Contraste del concepto.** El planteamiento del borrador de la Sesión 01, del que deriva este documento, se contrastó con el profesor de la asignatura, persona ajena al desarrollo, que le dio el visto bueno antes de empezar la Fase 0.")
    P(doc, "El cuerpo del documento (apartados 1 a 11) se ciñe a la extensión de 6 a 10 páginas que orienta la tabla 7.1 de la guía. El catálogo de señales y la arquitectura se detallan en la especificación de interfaces y en el documento de diseño, a los que se remite.")
    recuadro(doc, "En una frase", "El gemelo **actúa sobre el procesador** y **simula el ventilador**. Predice la temperatura a 30 segundos y, si va a superar el objetivo, limita ligeramente el procesador antes de que el firmware tenga que frenarlo de golpe.")
    H(doc, "1.1 Alcance funcional", 2)
    P(doc, "El alcance se acota con las siguientes cifras.")
    T(doc, ["Elemento", "Cantidad", "Detalle"],
      [["Activos físicos representados", "1", "Portátil Lenovo IdeaPad Slim 3 15IRH10"],
       ["Subsistemas térmicos modelados", "1", "Paquete del procesador, que incluye la CPU y la gráfica integrada"],
       ["Señales leídas del activo", "16", "Catálogo preliminar del apartado 6.3"],
       ["Elementos de la maqueta digital", "34", "En 9 sistemas, según la maqueta digital v0.1"],
       ["Señales de escritura sobre el activo real", "1", "Límite del estado máximo del procesador"],
       ["Señales de escritura simuladas", "1", "Velocidad del ventilador, solo dentro del simulador"],
       ["Modelos de comportamiento", "1", "Circuito térmico RC del paquete del procesador"],
       ["Modelos de diagnóstico", "1", "Reglas sobre la calidad de los datos y el estado de la refrigeración"],
       ["Simuladores del activo", "1", "Basado en el modelo RC calibrado con datos reales"],
       ["Usuarios", "2 roles activos", "Usuario del equipo y evaluador"]],
      [6.0, 2.6, 7.4], pie="Tabla 1. Alcance del gemelo en cifras")

    # 2 Contexto
    H(doc, "2. Contexto")
    H(doc, "2.1 El activo", 2)
    P(doc, "El activo físico es el portátil personal del alumno. Sus características se resumen en la tabla siguiente, con los datos obtenidos del propio equipo durante la Fase 0.")
    T(doc, ["Característica", "Valor"],
      [["Fabricante y modelo", "Lenovo IdeaPad Slim 3 15IRH10 (modelo 83K1), BIOS QDCN21WW"],
       ["Procesador", "Intel Core i7-13620H, 10 núcleos (6 de rendimiento y 4 de eficiencia) y 16 hilos"],
       ["Temperatura máxima de unión (TjMax)", "100 °C"],
       ["Gráfica", "Intel UHD Graphics integrada en el mismo encapsulado que la CPU. No hay gráfica dedicada"],
       ["Memoria", "16 GB DDR5 en doble canal, 8 GB soldados y 8 GB en un módulo SODIMM sustituible, a 4800 por limitación de la plataforma"],
       ["Almacenamiento", "SSD Micron NVMe de 1 TB, PCIe 4.0 x4, formato M.2 2242, con una segunda ranura libre"],
       ["Refrigeración", "2 ventiladores gobernados por el controlador embebido del fabricante, de 1900 a 5400 RPM según el propio firmware"],
       ["Sistema operativo", "Windows 11 Home, plan de energía Equilibrado"],
       ["Batería", "50 Wh de diseño, desgaste del 0,26 %"]],
      [5.5, 10.5], pie="Tabla 2. Características del activo", fuente="Lenovo (s. f.), Intel Corporation (2023) y lectura del equipo en la Fase 0")
    P(doc, "Como la gráfica está integrada en el mismo chip que el procesador, el sistema térmico es uno solo. El borrador de la Sesión 01 hablaba de la CPU y de la GPU por separado porque suponía una gráfica dedicada, y este documento corrige ese punto.")

    H(doc, "2.2 Resultados de la Fase 0 de viabilidad", 2)
    P(doc, "Antes de redactar este documento se comprobó, sobre el equipo real, qué datos se pueden leer y qué se puede controlar por software. La comprobación responde al error que la guía señala como más frecuente, diseñar modelos para señales que el activo no proporciona. Los ficheros de evidencia se encuentran en la carpeta docs del proyecto (fase0_diagnostico_admin, fase0_diagnostico_lhm, fase0_prueba_caso_b, fase0_prueba_caso_c y fase0_vigilancia_fnq).")
    P(doc, "**Se puede leer** la temperatura del paquete y de cada núcleo, la distancia a TjMax, la potencia del paquete (contadores RAPL), la frecuencia, la tensión y la carga de la CPU y de la gráfica integrada, con LibreHardwareMonitor 0.9.6 y el controlador PawnIO 2.2.0 como administrador. Las RPM del ventilador 1 se leen por la WMI de Lenovo, el modo de energía y el origen de la alimentación por la API de Windows, y la temperatura del SSD y del módulo SODIMM y la tensión, la corriente y la potencia de la batería también con LibreHardwareMonitor. **No se puede leer** el ventilador 2, la memoria soldada, el Wi-Fi, la batería ni la carcasa.")
    P(doc, "**No se pueden mover** los ventiladores (caso A, las clases de escritura responden Incompatible) ni el perfil de Lenovo (caso B, Windows acepta la orden pero el modo efectivo no cambia). **Sí se puede limitar** el estado máximo del procesador (caso C). En la prueba del 11/11/2026, con el cargador y 16 hilos al 100 %, el límite del 100 % dio 21,7 W y 3220 MHz con la temperatura subiendo de 58 a 70 °C en 60 s, y el del 60 % dio 15,3 W y 2470 MHz con la temperatura bajando de 69 a 62 °C. El ventilador apenas pasó de 2600 a 2700 RPM.")
    cifras(doc, [("−30 %", "potencia con el límite al 60 %", NARANJA),
                 ("8 a 12 s", "respuesta del actuador", CIAN_OSC),
                 ("100 °C", "TjMax del procesador", NAVY),
                 ("16", "señales legibles", CIAN_OSC)])
    P(doc, "El efecto del límite apareció entre 8 y 12 s después de aplicarlo, menos que el horizonte de predicción de 30 s, así que el gemelo tiene margen para actuar antes de llegar a la temperatura objetivo. Al terminar se restituyó el 100 % sin incidencias.")
    P(doc, "Durante la Fase 0 aparecieron además dos condiciones del entorno que el gemelo debe tener en cuenta. Con batería la potencia queda limitada por el sistema y el comportamiento térmico es distinto, por lo que los ensayos de calibración se realizarán siempre con el cargador conectado. En el modo de máxima eficiencia, Windows confina los procesos en segundo plano a los núcleos de eficiencia (EcoQoS), lo que obliga a excluir de esa política a los procesos de captura y de ensayo.")

    H(doc, "2.3 Decisión sobre el actuador", 2)
    recuadro(doc, "Decisión", "Actuador real, el **límite del estado máximo del procesador** (caso C). Actuador virtual, la **velocidad del ventilador**, solo dentro del simulador.", color=NARANJA, fondo="FFF7ED")
    P(doc, "De las tres alternativas previstas en la planificación, solo el caso C resulta viable. El actuador real del gemelo será el **límite del estado máximo del procesador**. La velocidad del ventilador, que era el actuador del borrador, se conserva como **actuador virtual dentro del simulador**, de modo que la pregunta del borrador sobre qué pasaría si se suben las RPM un 15 % se sigue pudiendo responder, aunque solo en simulación y declarándolo así.")
    P(doc, "Este actuador es seguro (reducir la potencia no puede dañar el hardware), continuo (de 0 a 100 %) y reversible al instante (basta con restituir el 100 %). Su contrapartida es que reduce el rendimiento, por eso el criterio de éxito mide la pérdida de rendimiento y no el ruido.")

    H(doc, "2.4 Actores y sistemas externos", 2)
    T(doc, ["Actor o sistema", "Rol", "Relación con el gemelo"],
      [["Usuario del equipo", "Administrador y operador", "Usa el portátil para sus tareas, consulta el cuadro de mando, fija la temperatura objetivo y los límites de seguridad, activa o pausa el modo automático y realiza el mantenimiento físico (limpieza, pasta térmica)"],
       ["Evaluador (profesor)", "Observador, solo lectura", "Consulta el cuadro de mando, los históricos y los resultados de los ensayos"],
       ["Controlador embebido de Lenovo", "Sistema externo", "Gobierna los ventiladores con su propia curva. El gemelo solo lee sus RPM"],
       ["Windows 11", "Sistema externo", "Expone la carga, el modo de energía y el origen de la alimentación, y aplica el límite del procesador que fija el gemelo"],
       ["LibreHardwareMonitor y PawnIO", "Sistema externo (software COTS)", "Proporcionan el acceso a los sensores internos del procesador"],
       ["Herramienta de carga", "Sistema externo de ensayo", "Genera cargas controladas al 25, 50, 75 y 100 % para calibrar y validar"]],
      [4.0, 3.6, 8.4], pie="Tabla 3. Actores y sistemas externos")
    P(doc, "La misma persona ejerce de administrador y de operador, pero los roles se mantienen separados para que cambiar los límites de seguridad sea una acción deliberada y distinta del uso diario.")

    # 3 Objetivos
    H(doc, "3. Objetivos priorizados y limitaciones")
    H(doc, "3.1 Objetivo", 2)
    recuadro(doc, "Objetivo", "El gemelo decidirá en tiempo real, durante cada carga sostenida, si conviene limitar de forma anticipada el estado máximo del procesador para mantener la temperatura del paquete por debajo de una temperatura objetivo y evitar el throttling del firmware, con la menor pérdida de rendimiento posible. La decisión la tomará el propio gemelo, dentro de unos límites de seguridad revisables por el usuario.")
    H(doc, "3.2 Criterio de éxito", 2)
    B(doc, [
        "**Cero eventos de throttling térmico** durante los ensayos de carga sostenida con el gemelo activo. Se considerará evento cualquier intervalo en que la temperatura del paquete alcance 94 °C o más, temperatura a la que el firmware de la plataforma empieza a reducir la frecuencia (decidido con los ensayos del 22/11 y del 24/11, en los que el freno actúa entre 94 y 95 °C, 5,5 °C por debajo de TjMax).",
        "**Temperatura del paquete** por debajo de la temperatura objetivo durante al menos el 95 % del tiempo de carga sostenida. La temperatura objetivo por defecto es de **90 °C**, con un margen de actuación de 2 °C, valores provisionales obtenidos por simulación. El ensayo de carga larga del 18/11/2026 confirmó que en el modo actual del fabricante la temperatura no pasa de 72 °C.",
        "**Pérdida de rendimiento acotada**. Una tarea de referencia de duración fija (por ejemplo, una compilación o un renderizado) no tardará con el gemelo más de un **20 %** de lo que tarda con el perfil de fábrica cuando la carga lleve al perfil de fábrica hasta la temperatura objetivo, y el gemelo no reducirá el límite con cargas que no la alcancen. La simulación estima una pérdida de entre el 13 y el 17 % en carga sostenida de 45 W con el modelo recalibrado, por lo que el 5 % de la versión anterior no era alcanzable sin aceptar throttling.",
        "**Error de predicción** de la temperatura a 30 segundos inferior a 3 °C de media, medido sobre datos no usados en la calibración, y, en los transitorios en que la temperatura cambia 3 °C o más, menor que el de una predicción ingenua por persistencia o extrapolación lineal. En la meseta la persistencia es casi perfecta y no sirve como referencia."])
    H(doc, "3.3 Objetivos esenciales y deseables", 2)
    P(doc, "Son **esenciales** la captura continua de datos con calidad, la predicción a 30 segundos, el lazo de control automático con vuelta a fábrica ante fallos, el cuadro de mando y la vigilancia del propio gemelo. Son **deseables** el análisis de escenarios, el simulador del activo, la detección de la degradación de la refrigeración y los informes periódicos.")
    H(doc, "3.4 Limitaciones", 2)
    B(doc, [
        "**Presupuesto nulo.** No se compra ningún sensor. Todo el software empleado es gratuito y de código abierto o del propio sistema operativo.",
        "**Tiempo.** El proyecto se desarrolla en ocho semanas de trabajo individual, según la planificación por fases del proyecto.",
        "**Disponibilidad de datos.** La lectura de los sensores internos exige permisos de administrador y un controlador del sistema. Solo se puede leer uno de los dos ventiladores y no se mide la temperatura ambiente.",
        "**Actuación.** El controlador embebido de Lenovo no permite mover los ventiladores ni cambiar sus perfiles por software, por lo que el único actuador real es el límite del procesador.",
        "**Seguridad del hardware.** El gemelo nunca fijará un límite por debajo del mínimo de seguridad (60 % por defecto, provisional por simulación) ni por encima del 100 % de fábrica, y devolverá el 100 % si deja de funcionar."])

    # 4 OV-1
    H(doc, "4. Vista operativa de alto nivel (OV-1)")
    P(doc, "La figura siguiente resume en un único gráfico el activo, el gemelo, los usuarios y los enlaces entre ellos. Todo el sistema se ejecuta en el propio portátil, en modo edge y sin servicios en la nube.")
    doc.add_picture(str(ov1), width=Cm(15.0))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption(doc, "Figura 1. Vista operativa de alto nivel del gemelo digital térmico")

    H(doc, "4.1 Escenarios de operación", 2)
    T(doc, ["Código", "Escenario", "Comportamiento esperado del gemelo"],
      [["ESC-01", "Carga sostenida (juego o renderizado de varios minutos)", "Predice que la temperatura superará el objetivo, aplica un límite pequeño antes de que ocurra y lo retira de forma gradual cuando deja de ser necesario. El cuadro de mando muestra la acción y su motivo"],
       ["ESC-02", "Carga con picos cortos (compilación)", "La histéresis evita que el límite suba y baje con cada pico. Si la predicción no supera el objetivo, el gemelo no actúa"],
       ["ESC-03", "La limitación máxima permitida no basta", "Mantiene el límite mínimo de seguridad y avisa al usuario para que reduzca la carga o revise la refrigeración"],
       ["ESC-04", "El gemelo deja de funcionar o el equipo se suspende", "Un vigilante independiente detecta la falta de latido y restituye el 100 % de fábrica. Al reanudar, el gemelo no actúa hasta tener datos frescos"],
       ["ESC-05", "Equipo funcionando con batería", "Registra los datos marcando el origen de la alimentación. Aplica la misma regla de control que con cargador. Con batería la plataforma ya limita la potencia, por lo que es raro que necesite actuar"],
       ["ESC-06", "Revalidación tras limpieza o cambio de pasta térmica", "El administrador lanza los ensayos de escalón, se recalibra el modelo y se registra la nueva versión con su error de validación"],
       ["ESC-07", "Demostración o desarrollo sin cargar el equipo", "Funciona en modo simulado con las mismas señales, indicando en todo momento que los datos son simulados"]],
      [1.8, 4.6, 9.6], pie="Tabla 4. Escenarios de operación")

    # 5 Capacidades del gemelo
    H(doc, "5. Capacidades del gemelo (servicios de usuario)")
    P(doc, "Cada capacidad se redacta como una frase verificable, con un código por familia y una prioridad. Las familias siguen la guía, OPE para el apoyo a la operación, SOS para el apoyo al mantenimiento del activo, ADI para el adiestramiento y la demostración y SGD para la monitorización y el sostenimiento del propio gemelo. La prioridad imprescindible se reserva para lo que es esencial y viable con los resultados de la Fase 0.")
    T(doc, ["Código", "Prioridad", "Descripción"],
      [["OPE-01", "Imprescindible", "El sistema predecirá la temperatura del paquete del procesador a 30 segundos con un error medio inferior a 3 °C, y a 60 segundos con un error declarado."],
       ["OPE-02", "Imprescindible", "El sistema estimará el tiempo restante hasta alcanzar la temperatura objetivo si se mantiene la carga actual."],
       ["OPE-03", "Imprescindible", "El sistema limitará de forma automática el estado máximo del procesador cuando la temperatura prevista a 30 segundos supere la temperatura objetivo menos un margen, con histéresis, y lo restituirá de forma gradual cuando deje de ser necesario."],
       ["OPE-04", "Imprescindible", "El sistema avisará al usuario cuando el límite mínimo de seguridad no baste para mantener la temperatura por debajo del objetivo."],
       ["OPE-05", "Imprescindible", "El sistema mostrará en un cuadro de mando la temperatura real frente a la prevista, la potencia, la frecuencia, las RPM, el límite aplicado, las acciones del gemelo y un testigo de throttling inminente."],
       ["OPE-06", "Deseable", "El sistema permitirá trabajar en modo recomendación, en el que propone el límite al usuario sin aplicarlo."],
       ["OPE-07", "Deseable", "El sistema responderá a preguntas de qué pasaría si, como mantener la carga actual diez minutos más, aplicar ahora un límite determinado o subir las RPM un 15 % (esta última solo en simulación)."],
       ["SOS-01", "Imprescindible", "El sistema registrará de forma continua la telemetría del activo con marca temporal UTC, calidad de comunicación y código de coherencia."],
       ["SOS-02", "Deseable", "El sistema estimará la resistencia térmica del conjunto y avisará de una posible degradación de la refrigeración (polvo o pasta térmica) cuando se aleje de la de referencia más de un 15 %, lo que equivale a unos 1,7 °C más a 22 W y se detecta promediando la meseta de cada carga sostenida. Con la tendencia de esas medidas estimará la fecha en que convendrá limpiar el disipador o cambiar la pasta."],
       ["SOS-03", "Deseable", "El sistema generará un informe semanal con los eventos de throttling evitados, el tiempo con límite activo y el rendimiento relativo."],
       ["ADI-01", "Deseable", "El sistema permitirá reproducir escenarios simulados (carga sostenida, ambiente caluroso, refrigeración degradada) para demostrar el funcionamiento del gemelo sin someter al equipo real."],
       ["SGD-01", "Imprescindible", "El sistema vigilará el estado de sus propios servicios (captura, modelo, control, cuadro de mando) y mostrará sus incidencias al administrador."],
       ["SGD-02", "Imprescindible", "El sistema restituirá el límite de fábrica del 100 % si el servicio de control deja de emitir su latido durante más de 5 segundos (cinco latidos perdidos de 1 s) o si el gemelo se detiene."],
       ["SGD-03", "Imprescindible", "El sistema no actuará con datos obsoletos y marcará como no válidas las muestras de un sensor que deje de actualizarse."],
       ["SGD-04", "Deseable", "El sistema registrará la versión del modelo y la fecha de su última calibración y avisará cuando corresponda revalidarlo."]],
      [1.8, 2.8, 11.4], pie="Tabla 5. Capacidades del gemelo")

    # 6 Plataforma
    H(doc, "6. Capacidades de la plataforma (servicios base)")
    T(doc, ["Código", "Prioridad", "Descripción"],
      [["PLA-01", "Imprescindible", "La plataforma adquirirá las señales del catálogo preliminar con un periodo de 1 segundo."],
       ["PLA-02", "Imprescindible", "La plataforma almacenará los datos en una base de datos local de series temporales (InfluxDB, decidido en el documento de diseño) y en un lago de datos."],
       ["PLA-03", "Imprescindible", "La plataforma ejecutará el modelo térmico como proceso de backend en tiempo casi real, nunca dentro de la interfaz."],
       ["PLA-04", "Deseable", "La plataforma ofrecerá un simulador del activo, basado en el modelo calibrado, que publique las mismas señales que el activo real y sea intercambiable con él. Cada dato indicará si su origen es real o simulado, y los datos simulados nunca se usarán para validar el modelo ni en el experimento comparativo."],
       ["PLA-05", "Imprescindible", "Todos los componentes usarán el reloj del sistema sincronizado por NTP y marcas temporales en UTC."],
       ["PLA-06", "Imprescindible", "La única escritura permitida sobre el activo real será el límite del estado máximo del procesador, incluido en una lista blanca. Todo el sistema funcionará en local, sin exponer puertos a la red."],
       ["PLA-07", "Imprescindible", "El gemelo se podrá desplegar en otra máquina de forma reproducible. El conector se instalará como proceso nativo de Windows, porque necesita acceso directo al hardware, y el resto de servicios se ejecutará en contenedores orquestados."]],
      [1.8, 2.8, 11.4], pie="Tabla 6. Capacidades de la plataforma")

    H(doc, "6.1 Modelo térmico", 2)
    P(doc, "El modelo de comportamiento es un circuito térmico RC con base física, en el que las capacidades térmicas y las resistencias relacionan la potencia disipada, la temperatura del paquete y la temperatura ambiente efectiva. La resistencia del disipador al aire depende de las RPM, que el controlador embebido mueve por su cuenta, de modo que se puede calibrar con datos reales y sirve también al simulador para estudiar el ventilador virtual. La temperatura ambiente no se mide y se estima. El polvo y la pasta térmica no se modelan, pero su efecto se detecta como una deriva de la resistencia (SOS-02). El límite del procesador entra a través de la potencia, así que el mismo modelo predice y evalúa cada acción. El modelo construido (MOD-001, tres nodos, presupuesto de turbo y observador de Kalman), su calibración y su validación frente a las predicciones ingenuas están en el documento del modelo.")

    H(doc, "6.2 Modelo de diagnóstico", 2)
    P(doc, "Un conjunto de reglas sencillas relacionará estados y señales con modos de fallo, en concreto el sensor congelado, la lectura imposible por falta de permisos o de controlador, el ventilador detenido con carga alta, la deriva de la resistencia térmica, el funcionamiento con batería o en ahorro de energía y la temperatura del SSD o de la memoria cerca de los límites que declara su fabricante (85 °C de aviso en el SSD y 55 °C de límite alto en el módulo SODIMM).")

    H(doc, "6.3 Señales", 2)
    P(doc, "Las señales siguen la nomenclatura EQUIPO.magnitud.cualificador de la guía, con valor, calidad y coherencia (V, Q y K) y marca temporal UTC, y el prefijo de cada tag es el identificador de su elemento en la maqueta digital. Son 16 señales de lectura del activo, una única escritura (el límite del procesador, con lista blanca), la orden del ventilador virtual del simulador y las salidas del gemelo. La temperatura del SSD y la de la memoria SODIMM no entran en el modelo principal, porque esas piezas disipan por el chasis, y se usan para vigilar el interior del equipo. El catálogo completo, con una ficha por tag, está en la especificación de interfaces.")

    # 7 Sostenimiento
    H(doc, "7. Sostenimiento del propio gemelo")
    B(doc, [
        "**Revalidación del modelo** tras cada limpieza o cambio de pasta, tras cualquier actualización de BIOS, de Windows o de LibreHardwareMonitor que afecte a los sensores y al menos una vez al mes, con una versión nueva del modelo y su error de validación.",
        "**Versiones e identificadores únicos** para modelos (una carpeta por versión), documentos, requisitos y señales, que nunca se reutilizan.",
        "**Incidencias, copias y entornos**, con registro central de incidencias visible en el cuadro de mando, copias de seguridad con restauración probada y un entorno de desarrollo sobre el simulador separado del de operación.",
        "**Vigilancia de dependencias externas**, porque los identificadores WMI de Lenovo y los nombres de los sensores pueden cambiar con una actualización. El código K marca como no válidas las señales que dejen de responder."])

    # 8 Arquitectura de contexto
    H(doc, "8. Arquitectura propuesta a nivel de contexto")
    P(doc, "La arquitectura sigue las capas de la guía, adaptadas a un activo que es a la vez el equipo donde se ejecuta el gemelo. El activo y sus sensores, un conector nativo que lee el hardware, asigna V, Q y K y escribe el único tag permitido, una plataforma local con bus de mensajes, historian y lago de datos, los modelos y servicios en contenedores, un cuadro de mando 3D local y, de forma transversal, la hora UTC, el vigilante independiente con vuelta a fábrica y el funcionamiento sin red. El documento de diseño detalla cada capa, sus decisiones y sus interfaces.")

    # 9 Fuera de alcance
    H(doc, "9. Fuera del alcance")
    P(doc, "Quedan fuera el control real de los ventiladores, que el controlador embebido no permite y se estudia solo en simulación, la gráfica dedicada, que el equipo no tiene, los modos de refrigeración de Lenovo (Fn+Q), que no son accesibles por software, el modelado explícito del polvo y de la pasta térmica, que se detectan por su efecto, la medida de la temperatura ambiente, que se estima, y cualquier servicio en la nube.")

    # 10 Marco formal
    H(doc, "10. Marco formal actualizado")
    P(doc, "La tabla recoge el marco formal del borrador de la Sesión 01 con los cambios que introduce la Fase 0.")
    T(doc, ["Símbolo", "Significado", "En este sistema", "Cambio respecto al borrador"],
      [["St", "Estado físico", "Temperatura real del die, del disipador y del aire interior, resistencia térmica real", "Se elimina la GPU dedicada"],
       ["Ot", "Observaciones", "Temperatura del paquete y por núcleo, distancia a TjMax, potencia, frecuencia, carga, RPM del ventilador 1, modo de energía y origen de la alimentación", "Se añaden la potencia medida, el modo de energía y la alimentación"],
       ["Ut", "Entradas de control", "**Límite del estado máximo del procesador** (real) y velocidad del ventilador (solo simulada)", "**El ventilador pasa de actuador real a actuador virtual**"],
       ["Dt", "Estado digital", "Parámetros del modelo RC (C, R(rpm), temperatura ambiente efectiva) recalibrados con datos", "Sin cambios de fondo"],
       ["Qt", "Cantidades de interés", "Temperatura prevista a 30 y 60 s, tiempo hasta la temperatura objetivo y límite óptimo del procesador", "El RPM óptimo se sustituye por el límite óptimo"],
       ["Rt", "Recompensa", "Eventos de throttling evitados, tiempo con límite activo y rendimiento relativo frente al perfil de fábrica", "El ruido se sustituye por la pérdida de rendimiento"]],
      [1.6, 2.6, 6.6, 5.2], pie="Tabla 7. Marco formal")

    # 11 Riesgos y puntos abiertos
    H(doc, "11. Riesgos y puntos abiertos")
    P(doc, "Los demás puntos (TBD-03 a TBD-09), ya decididos o a la espera de datos de uso diario, se recogen con su estado en la especificación de requisitos.")
    T(doc, ["Código", "Riesgo o punto abierto", "Tratamiento"],
      [["R-01", "En uso real el procesador queda limitado por potencia y puede no acercarse a TjMax, de modo que no haya throttling térmico que evitar", "Revisado con los ensayos del 22/11. Con una carga ligera la CPU se queda en unos 21,5 W y 72 °C. Con una carga intensa el turbo llega a 47 W y el chip a 94-95 °C, donde el gemelo sí tiene que actuar. MOD-001 incluye el presupuesto de turbo (PL1 de 25 W y tau de 79 s)"],
       ["R-02", "La lectura de sensores exige administrador y el controlador PawnIO", "Ejecución del conector como tarea programada con privilegios y documentación del procedimiento de instalación"],
       ["R-03", "El proceso de monitorización se cierra o el equipo entra en suspensión", "Vigilante independiente con vuelta a fábrica (SGD-02) y rechazo de datos obsoletos (SGD-03)"],
       ["R-04", "Windows ralentiza el conector en modo de máxima eficiencia", "Exclusión del proceso de la política EcoQoS, ya probada en la Fase 0"],
       ["R-05", "Una actualización cambia las interfaces de Lenovo o de los sensores", "Códigos de coherencia, vigilancia de dependencias y revalidación"],
       ["TBD-01", "Temperatura objetivo y margen de actuación", "Provisional por simulación, 90 °C con un margen de 2 °C. El ensayo de carga larga confirmó que el modo actual no llega, falta un modo de más potencia"],
       ["TBD-02", "Límite mínimo de seguridad del procesador", "Provisional por simulación, 60 %. Se confirmará con ensayos de usabilidad"]],
      [1.8, 6.4, 7.8], pie="Tabla 8. Riesgos y puntos abiertos")

    bibliografia(doc, ["guia", "grieves", "kritzinger", "tao", "rasheed", "dtc", "iso23247", "milstd498", "intel", "psref", "lhm"], "12. Bibliografía")

    # Anexos
    H(doc, "Anexo A. Glosario")
    P(doc, "El glosario es común a todos los documentos del proyecto, que remiten a él.")
    T(doc, ["Término", "Definición"],
      sorted(GLOSARIO_EXTRA + [["CONOPS", "Concepto de operación. Documento que describe el sistema desde el punto de vista de sus usuarios y escenarios de uso"],
       ["Controlador embebido (EC)", "Microcontrolador del fabricante que gobierna los ventiladores y otras funciones del portátil con independencia del sistema operativo"],
       ["EcoQoS", "Política de Windows que reduce la prioridad y la frecuencia de los procesos en segundo plano para ahorrar energía"],
       ["LibreHardwareMonitor", "Programa y librería de código abierto que lee los sensores de hardware de un PC"],
       ["Maqueta digital", "Representación estructural del activo, con un identificador por elemento, sus atributos, su documentación y sus tags"],
       ["OV-1", "Gráfico operativo de alto nivel que muestra el escenario, los actores y los sistemas externos"],
       ["PawnIO", "Controlador firmado de Windows que da acceso a los registros internos del procesador a programas como LibreHardwareMonitor"],
       ["PROCTHROTTLEMAX", "Parámetro del plan de energía de Windows que fija el estado máximo del procesador, en porcentaje"],
       ["RAPL", "Contadores internos de Intel que miden la energía consumida por el procesador"],
       ["SODIMM", "Módulo de memoria extraíble para portátiles, que en este equipo incorpora un sensor de temperatura"],
       ["TBD", "Pendiente de definir. Se usa en lugar de inventar un valor"],
       ["Thermal throttling", "Reducción automática de la frecuencia del procesador por parte del firmware al acercarse a su temperatura máxima"],
       ["TjMax", "Temperatura máxima de unión del procesador fijada por el fabricante, 100 °C en este equipo"],
       ["V, Q, K", "Valor, calidad de comunicación y coherencia del valor de cada señal"],
       ["WMI", "Interfaz de Windows para consultar y gestionar componentes del sistema, que Lenovo usa para exponer funciones propias"]], key=lambda x: x[0].lower()),
      [4.2, 11.8], pie="Tabla 9. Glosario", tam=9)

    H(doc, "Anexo B. Trazabilidad hacia las necesidades de origen")
    P(doc, "La tabla relaciona cada decisión del borrador de la Sesión 01 con las capacidades que la recogen en este documento.")
    T(doc, ["Decisión del borrador", "Capacidades"],
      [["Decidir en tiempo real si actuar de forma anticipada para evitar el throttling", "OPE-01, OPE-02, OPE-03"],
       ["Actuación automática dentro de un límite de seguridad revisable por el usuario", "OPE-03, OPE-04, PLA-06"],
       ["Lectura cada 1 o 2 segundos en local, sin nube, con base de datos local", "PLA-01, PLA-02, PLA-06, SOS-01"],
       ["Punto frágil, cierre del proceso o ahorro de energía", "SGD-01, SGD-02, SGD-03"],
       ["Modelo RC que extrapola la temperatura a 30 o 60 segundos", "OPE-01, PLA-03"],
       ["Análisis de mantener la carga diez minutos más y de subir las RPM un 15 %", "OPE-07, PLA-04, ADI-01"],
       ["Aviso al usuario si la actuación no basta", "OPE-04"],
       ["Tolerancia de 3 °C a 30 segundos", "OPE-01"],
       ["Revalidación tras limpieza o cambio de pasta y al menos mensual", "SGD-04, SOS-02"],
       ["Dejar fuera del modelo el polvo y la pasta térmica", "Apartado 6.1 y SOS-02 (detección por diferencia)"]],
      [10.0, 6.0], pie="Tabla 10. Trazabilidad con el borrador de la Sesión 01")

    doc.save(OUT)
    return OUT


def paginas_de_titulos(docx_path):
    """Convierte con LibreOffice y localiza la pagina de cada titulo (para el indice)."""
    import pymupdf
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(docx_path)],
                       check=True, capture_output=True)
        pdf = pymupdf.open(str(Path(tmp) / (Path(docx_path).stem + ".pdf")))
        textos = [" ".join(pg.get_text().split()) for pg in pdf]
        pdf.close()
    res = {}
    for _, titulo in TITULOS:
        for n in range(2, len(textos)):  # se saltan la portada y la pagina del indice
            if titulo in textos[n]:
                res[titulo] = n + 1
                break
    return res


if __name__ == "__main__":
    construir()                                   # 1. recoge los titulos
    TITULOS_PREVIOS[:] = list(TITULOS)
    construir({t: "00" for _, t in TITULOS})      # 2. indice con la misma longitud
    pag = paginas_de_titulos(OUT)
    print(construir(pag))                         # 3. indice definitivo
    faltan = [t for _, t in TITULOS if t not in pag]
    print("Titulos sin pagina", faltan)
