# Genera la especificación de interfaces (paso 4 de la guía) con las fichas de tag, a partir de
# docs/interfaces/interfaces.json, docs/diseno/arquitectura.json y la última verificación de captura.
# Uso. python docs/fuentes/generar_interfaces.py (tres pasadas para el índice)
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generar_conops as E  # noqa: E402

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.shared import Cm, Pt  # noqa: E402

DOCS = E.DOCS
I = json.loads((DOCS / "interfaces" / "interfaces.json").read_text(encoding="utf-8"))
A = json.loads((DOCS / "diseno" / "arquitectura.json").read_text(encoding="utf-8"))
VER = sorted((DOCS / "verificacion").glob("prueba_captura_*.json"))[-1]
V = json.loads(VER.read_text(encoding="utf-8"))
OUT = DOCS / "Interfaces_Gemelo_Termico_Caride_Alex.docx"
FIG = DOCS / "figuras" / "interfaces_bloques.png"
VERSION = I["documento"]["version"]
NAVY, CIAN, CIAN_C, NAR, NAR_C = "#" + E.NAVY, "#" + E.CIAN_OSC, "#" + E.CIAN_CLARO, "#" + E.NARANJA, "#" + E.NARANJA_CLARO
E.ETIQUETAS.update({"Lectura": (E.VERDE_CLARO, "166534"), "Escritura (lista blanca)": (E.NARANJA_CLARO, "9A3412"),
                    "Escritura solo simulada": (E.CIAN_CLARO, E.CIAN_OSC), "Salida del gemelo": ("F1F5F9", E.NAVY),
                    "Implementada": (E.VERDE_CLARO, "166534"), "Implementada (lectura)": (E.VERDE_CLARO, "166534"),
                    "Implementada para el registrador": ("FEF9C3", "854D0E"), "Prevista en la Fase 4": ("F1F5F9", E.GRIS_TEXTO),
                    "Cumple": (E.VERDE_CLARO, "166534"), "No cumple": (E.ROJO_CLARO, "991B1B")})


def figura_bloques(ruta):
    fig, ax = plt.subplots(figsize=(12.5, 6.2), dpi=200)
    ax.set_xlim(0, 125)
    ax.set_ylim(0, 62)
    ax.axis("off")

    def caja(x, y, w, h, tit, sub, fc, ec, ls="-"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=1.0", facecolor=fc, edgecolor=ec, linewidth=1.5, linestyle=ls))
        ax.text(x + w / 2, y + h * 0.64, tit, ha="center", va="center", fontsize=8.6, weight="bold", color=NAVY)
        ax.text(x + w / 2, y + h * 0.27, sub, ha="center", va="center", fontsize=6.8, color="#334155", linespacing=1.15)

    def enlace(x1, y1, x2, y2, ident, proto, color=NAVY, ls="-"):
        ax.plot([x1, x2], [y1, y2], color=color, lw=1.8, ls=ls)
        xm, ym = (x1 + x2) / 2, (y1 + y2) / 2
        ax.text(xm, ym + 1.0, ident, ha="center", va="bottom", fontsize=7.6, weight="bold", color=color,
                bbox=dict(facecolor="white", edgecolor="none", pad=0.4))
        ax.text(xm, ym - 1.0, proto, ha="center", va="top", fontsize=6.4, color="#334155", linespacing=1.1)

    caja(2, 22, 20, 18, "Activo PC1", "LibreHardwareMonitor y PawnIO\nWMI de Lenovo\nAPI Win32 y de energía", "#FFF7ED", "#c2410c")
    caja(32, 24, 17, 14, "UD-01 conector", "proceso nativo\ncon administrador", NAR_C, NAR)
    caja(59, 24, 17, 14, "UD-03 mosquitto", "bus MQTT\ninterfaz local", CIAN_C, CIAN)
    caja(88, 44, 18, 12, "UD-05 registrador", "lago e historian", CIAN_C, CIAN)
    caja(88, 25, 18, 12, "Servicios", "modelo, control, alertas\nescenarios, diagnóstico", CIAN_C, CIAN)
    caja(88, 6, 18, 12, "UD-12 interfaz", "web 3D, puerto 8550", CIAN_C, CIAN)
    caja(110, 50, 14, 10, "InfluxDB", "UD-04, puerto 8086", CIAN_C, CIAN)
    caja(110, 36, 14, 10, "Lago", "data/lago JSONL", "#f1f5f9", "#94a3b8")
    caja(110, 7, 14, 10, "Usuario", "navegador local", "#f1f5f9", "#94a3b8")
    enlace(22, 31, 32, 31, "IF-01", ".NET, COM,\nWin32", color=NAR)
    enlace(49, 31, 59, 31, "IF-02", "MQTT 1883\nusuario y clave")
    enlace(76, 34, 88, 50, "IF-03", "MQTT")
    enlace(76, 31, 88, 31, "IF-03", "MQTT")
    enlace(76, 28, 88, 12, "IF-03", "MQTT")
    enlace(106, 52, 110, 55, "IF-04", "")
    enlace(106, 47, 110, 41, "IF-05", "")
    enlace(106, 12, 110, 12, "IF-06", "HTTP y\nWebSocket")
    ax.text(62.5, 61.5, "Interfaces del gemelo digital térmico", ha="center", va="top", fontsize=12, weight="bold", color=NAVY)
    ax.text(62.5, 58.3, "Todas las interfaces están implementadas. El simulador (IF-07) sustituye al conector con el perfil sim.",
            ha="center", va="top", fontsize=7.8, color="#334155")
    fig.savefig(ruta, bbox_inches="tight", facecolor="white")
    plt.close(fig)


NUM = [0]


def pie(t):
    NUM[0] += 1
    return f"Tabla {NUM[0]}. {t}"


def ficha(doc, t):
    """Ficha de tag según la plantilla 10.2 de la guía."""
    filas = [["Nombre", f"**{t['t']}**"], ["Elemento de la maqueta", t["elemento"]], ["Tipo y unidad", f"{t['tipo']}{', ' + t['unidad'] if t['unidad'] else ''}"],
             ["Rango físico", t["rango"]], ["Origen", t["origen"]], ["Periodo o disparo", t["periodo"]], ["Sentido", t["sentido"]],
             ["Calidad y coherencia", t["reglas"]], ["Servicios que la usan", t["usan"]], ["Descripción", t["descripcion"]]]
    tabla = E.tabla_base(doc, 2, [4.2, 12.2])
    for k, (a, b) in enumerate(filas):
        celdas = tabla.rows[0].cells if k == 0 else tabla.add_row().cells
        for c in celdas:
            E.margen_celda(c, 30, 30, 90, 90)
        r = celdas[0].paragraphs[0].add_run(a)
        r.bold, r.font.size, r.font.color.rgb = True, Pt(8.2), E.rgb(E.CIAN_OSC)
        if b in E.ETIQUETAS:
            fondo, color = E.ETIQUETAS[b]
            r2 = celdas[1].paragraphs[0].add_run(b)
            r2.bold, r2.font.color.rgb = True, E.rgb(color)
            E.sombrear(celdas[1], fondo)
        else:
            E.runs(celdas[1].paragraphs[0], b, color_negrita=E.NAVY)
        for c in celdas:
            for p in c.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                for rr in p.runs:
                    rr.font.size = Pt(8.2)
        if k == 0:
            E.sombrear(celdas[0], E.CIAN_MUY_CLARO)
            E.sombrear(celdas[1], E.CIAN_MUY_CLARO)
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    for fila in tabla.rows:          # la ficha nunca se parte entre dos páginas
        cs = OxmlElement("w:cantSplit")
        cs.set(qn("w:val"), "true")
        fila._tr.get_or_add_trPr().append(cs)
        for c in fila.cells:
            for p in c.paragraphs:
                p.paragraph_format.keep_with_next = True
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def construir(paginas=None):
    NUM[0] = 0
    E.TITULOS.clear()
    figura_bloques(FIG)
    doc = Document()
    E.estilo_base(doc)
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.3)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    E.cabecera_y_pie(sec, f"ICD  ·  Gemelo digital térmico  ·  v{VERSION}")
    E.portada(doc, DOCS / "figuras" / "barra_termica.png", titulo="Especificación de interfaces", sigla="ICD",
              lema=f"{len(I['interfaces'])} interfaces, {len(I['flujos'])} tipos de mensaje y {len(I['tags'])} fichas de tag",
              version=f"{VERSION}, 2 de diciembre de 2026", paso="4 de 9, conexión con el activo")
    p = doc.add_paragraph()
    r = p.add_run("Control de versiones")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), E.rgb(E.NAVY)
    E.T(doc, ["Versión", "Fecha", "Cambios"], [["0.1", "22/11/2026", "Primera versión, tras implementar y verificar la captura de la Fase 1."],
                                           ["0.2", "24/11/2026", "Todas las interfaces implementadas. IF-01 escribe el límite con la API de energía en las tres clases de núcleo, IF-06 pasa a un cuadro de mando 3D con WebSocket y se añade IF-07 para el simulador. Nuevos flujos MSG-08 a MSG-11 y cuatro tags de salida del gemelo."],
                                           ["0.3", "25/11/2026", "Mejoras del cuadro de mando. Tag PC1.CPU.cores.temperature (temperatura de cada núcleo cada 2 s), tag GD.PC1.temperature.sin_gemelo (lo que habría sin el gemelo), MSG-12 con el contexto de cada orden del control e IF-06 con la repetición de episodios del historian."],
                                           ["0.4", "26/11/2026", "Tags GD.PC1.diag.mantenimiento (mantenimiento predictivo de la refrigeración) y GD.PC1.temperature.max30 (pico previsto en 30 s, usado por el control), y PC1.GPU.load y PC1.CPU.load como entradas del modelo v1.2."],
                                           ["0.5", "01/12/2026", "Revisión con la rúbrica de la asignatura. Nuevos apartados 3.4, comportamiento ante la desconexión del activo y de cada enlace, y 3.5, suscripción y acceso a los históricos. Fuente de cada figura y tabla y bibliografía. Referencias a la SRS v0.9 y al SDD v0.5."],
                                           ["0.6", "02/12/2026", "Tag GD.PC1.temperature.max30.limites para la estrategia predictiva del control y estrategia en MSG-07. IF-06 con los avisos de Windows y la recalibración del modelo."]], [2.0, 2.6, 11.8])
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    r = p.add_run("Índice")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), E.rgb(E.NAVY)
    E.borde_parrafo(p._p, color=E.CIAN, sz=12, space=4)
    E.indice(doc, paginas or {})
    doc.add_page_break()

    E.H(doc, "1. Introducción")
    E.P(doc, "El presente documento es la especificación de interfaces (ICD) del gemelo digital de la gestión térmica de la CPU del portátil PC1. Corresponde al paso 4 del método de la guía, conectar el activo, y fija con precisión qué datos se intercambian, en qué formato, por qué camino, con qué frecuencia y con qué garantías. Se redacta después de implementar y verificar la captura de la Fase 1, de modo que describe interfaces que ya funcionan y no solo previstas.")
    E.cifras(doc, [(str(len(I["interfaces"])), "interfaces", E.NAVY), (str(len(I["flujos"])), "tipos de mensaje", E.CIAN_OSC),
                   (str(sum(1 for t in I["tags"] if t["sentido"] == "Lectura")), "tags de lectura", E.CIAN_OSC),
                   (str(sum(1 for t in I["tags"] if t["sentido"].startswith("Escritura ("))), "tag de escritura real", E.NARANJA)])
    doc.add_picture(str(FIG), width=Cm(16.4))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    E.caption(doc, "Figura 1. Diagrama de bloques de las interfaces y sus protocolos")
    E.H(doc, "1.1 Documentos de referencia", 2)
    E.T(doc, ["Código", "Documento"],
        [["DOC-01", "Guía para la construcción de un gemelo digital, apartado 4.5 y anexo 10.2"],
         ["DOC-02", "Especificación de requisitos (SRS) v0.10"], ["DOC-03", "Documento de diseño (SDD) v0.6"],
         ["DOC-04", "Maqueta digital del activo PC1 v0.1"], ["DOC-05", f"Prueba de verificación de la captura ({VER.name})"]],
        [2.0, 14.4], pie=pie("Documentos de referencia"), tam=9)

    E.H(doc, "2. Información intercambiada")
    E.T(doc, ["Interfaz", "Nombre", "Extremos", "Protocolo", "Sentido", "Estado"],
        [[x["id"], x["nombre"], x["extremos"], x["protocolo"], x["sentido"], x["estado"]] for x in I["interfaces"]],
        [1.4, 2.4, 3.0, 4.4, 3.0, 2.2], pie=pie("Interfaces del gemelo"), tam=7.8)

    E.H(doc, "3. Descripción lógica")
    E.H(doc, "3.1 Transporte y seguridad", 2)
    E.B(doc, ["**Transporte.** Todas las interfaces son locales. El bus y el historian se publican solo en la dirección 127.0.0.1 y los contenedores se comunican por la red interna gd-net de Docker. Ningún dato sale del equipo (REQ-0120).",
              "**Autenticación.** El bus no admite conexiones anónimas. Cada servicio tiene su propio usuario y su contraseña aleatoria, y el historian exige un token. Las credenciales se guardan en config/.env, fuera del control de versiones.",
              "**Cifrado.** No se usa TLS porque el tráfico nunca abandona el equipo. Si en el futuro el gemelo se consultara desde otra máquina, el bus pasaría a TLS con certificados, como recomienda la guía.",
              "**Escritura.** Solo el conector escribe sobre el activo, y solo el tag PC1.CPU.powerlimit.command entre el 60 y el 100 % (lista blanca, desde la Fase 3). El vigilante solo puede escribir el valor de fábrica del 100 %."])
    E.H(doc, "3.2 Secuencia de conexión", 2)
    E.T(doc, ["Paso", "Qué ocurre", "Detalle"],
        [["1", "Conexión", "El servicio abre la sesión MQTT con su usuario y contraseña y un identificador de cliente fijo"],
         ["2", "Última voluntad", "El conector deja registrado en el bus un mensaje de estado caído, que el bus publica si se pierde la conexión sin despedirse"],
         ["3", "Suscripción", "Cada servicio se suscribe a los temas que necesita, con comodines por familia de señales"],
         ["4", "Intercambio", "Mensajes de señal, salidas del gemelo y órdenes, con un latido cada segundo"],
         ["5", "Pérdida de conexión", "El conector sigue leyendo y guarda en data/buffer. Al reconectar reenvía lo guardado por el tema de reenvío, con sus marcas de tiempo originales"],
         ["6", "Cierre", "El servicio publica su latido con estado parado y se desconecta de forma ordenada"]],
        [1.2, 3.2, 12.0], pie=pie("Secuencia de conexión al bus"), tam=8.6)
    E.H(doc, "3.3 Concepto de tag", 2)
    E.P(doc, "Cada señal viaja con la estructura de tag de la guía, valor, calidad de comunicación y coherencia, con su marca temporal UTC. El nombre sigue la nomenclatura EQUIPO.magnitud.cualificador y su prefijo es el identificador del elemento en la maqueta digital.")
    E.T(doc, ["Campo", "Tipo", "Descripción"], [[c["campo"], c["tipo"], c["descripcion"]] for c in A["campos_mensaje"]],
        [1.6, 2.6, 12.2], pie=pie("Campos de un mensaje de señal"), tam=8.6)
    E.T(doc, ["Código K", "Significado"], [[c["codigo"], c["significado"]] for c in A["codigos_k"]], [2.4, 14.0],
        pie=pie("Códigos de coherencia"), tam=8.6)

    E.H(doc, "3.4 Comportamiento ante desconexión", 2)
    E.P(doc, "Cada enlace puede fallar por separado. La tabla recoge qué detecta el gemelo, cómo reacciona y en qué estado queda el activo, que en ningún caso se queda con un límite por debajo del 100 % sin un gemelo vivo que lo vigile.")
    E.T(doc, ["Fallo", "Detección", "Reacción", "Estado del activo"],
        [["Un sensor deja de responder (LibreHardwareMonitor, WMI de Lenovo)", "El conector publica el tag con calidad Q distinta de 0 y valor nulo", "El modelo y el control descartan las muestras con Q mala o demasiado antiguas y el control deja de decidir (REQ-0083). Si pasan 30 s sin temperatura válida el control restituye el 100 %", "Valor de fábrica"],
         ["El bus o Docker se caen", "El conector pierde la sesión MQTT", "El conector sigue leyendo y guarda en data/buffer. Al reconectar reenvía lo guardado con sus marcas originales, sin huecos en el lago ni en el historian (576 mensajes el 22/11)", "Sin cambios, el vigilante actúa si el control deja de emitir latido"],
         ["El conector se cae o se cuelga", "Última voluntad con estado caído o 3,5 s sin latido", "El vigilante restituye el 100 % por la API de energía (0,5 a 3,7 s en las pruebas, REQ-0080) y el diagnóstico avisa con DIA-SERVICIO", "Valor de fábrica"],
         ["El control se cae o se cuelga", "3,5 s sin latido del control", "El vigilante restituye el 100 % y la tarea o Docker relanzan el servicio", "Valor de fábrica"],
         ["El equipo entra en espera moderna", "Hueco en las marcas temporales al reanudar", "El modelo reinicia el observador si el hueco supera 10 s y el control vuelve a decidir con datos frescos", "El límite vigente, vigilado de nuevo al reanudar"],
         ["El equipo se reinicia con el límite bajado", "El vigilante arranca con el sistema", "Restituye el 100 % en las tres clases antes de que arranque el resto (103 ms tras arrancar, REQ-0081)", "Valor de fábrica"]],
        [3.4, 3.4, 6.8, 2.8], pie=pie("Comportamiento ante la desconexión del activo y de cada enlace"), tam=7.8)
    E.H(doc, "3.5 Suscripción y acceso a los históricos", 2)
    E.B(doc, ["**Suscripción.** Un consumidor se suscribe por familias de temas con comodines, gd/pc1/tag/+ para la telemetría, gd/pc1/gd/+ para las salidas del gemelo y gd/pc1/evento/+ para los eventos, siempre con un usuario del bus y dentro de lo que permite su lista de acceso. Los mensajes de configuración y de estado del sistema van retenidos, de modo que un servicio que se conecta recibe el último valor sin esperar.",
              "**Historian.** InfluxDB guarda cada tag en el bucket telemetria durante 120 días, con las etiquetas t (nombre del tag) y src (real o sim) y los campos v (valor numérico), v_txt (texto), q, k y seq. Se consulta con Flux por la API HTTP de la dirección local con el token del historian, como hace src/captura/consultar_historian.py.",
              "**Cuadro de mando.** El usuario no recibe nunca el token. El servidor del cuadro de mando consulta el historian en su nombre y ofrece GET /api/episodio con un tramo de como mucho 3 h, que alimenta la repetición de episodios.",
              "**Lago.** Los ficheros data/lago/AAAA-MM-DD.jsonl conservan cada mensaje tal como llegó y permiten volver a procesar cualquier periodo con otra versión del modelo."])

    E.H(doc, "4. Especificación funcional")
    E.H(doc, "4.1 Catálogo de señales", 2)
    E.T(doc, ["Tag", "Tipo", "Unidad", "Periodo", "Sentido"],
        [[t["t"], t["tipo"], t["unidad"] or "", t["periodo"], t["sentido"]] for t in I["tags"]],
        [6.2, 1.8, 1.6, 3.2, 3.6], pie=pie("Catálogo de señales (el detalle está en las fichas del anexo A)"), tam=8)
    E.H(doc, "4.2 Flujo de mensajes", 2)
    E.T(doc, ["Mensaje", "Nombre", "Tema", "Origen y destino", "Objetivo", "Restricción de tiempo"],
        [[m["id"], m["nombre"], m["tema"], f"De {m['origen'].lower()} a {m['destino'].lower()}", m["objetivo"], m["tiempo"]] for m in I["flujos"]],
        [1.5, 2.2, 3.2, 3.6, 3.2, 2.7], pie=pie("Mensajes del bus"), tam=7.6)
    E.H(doc, "4.3 Ejemplos de mensajes", 2)
    E.P(doc, "Los ejemplos se muestran campo a campo con valores reales registrados durante la verificación.")
    E.T(doc, ["Campo", "Valor de una señal (MSG-01)", "Valor de un latido (MSG-02)", "Orden de límite (MSG-05)"],
        [["t o tema", "PC1.CPU.temperature", "gd/pc1/latido/conector", "gd/pc1/cmd/powerlimit"],
         ["v", "47,0", "estado leyendo", "80"],
         ["q y k", "0 y 0", "", ""],
         ["ts", "UTC en ISO 8601 con milisegundos", "UTC en ISO 8601 con milisegundos", "UTC en ISO 8601 con milisegundos"],
         ["src", "real", "", ""],
         ["seq", "1193", "contador de ciclos", "identificador de la orden"],
         ["otros", "", "", "motivo y predicción que la provocó"]],
        [2.4, 4.6, 4.6, 4.8], pie=pie("Ejemplos de mensajes"), tam=8.2)

    E.H(doc, "5. Especificación física")
    E.P(doc, "No hay cableado ni hardware adicional. Todas las interfaces se ejecutan dentro del portátil PC1, que es a la vez el activo y el nodo de ejecución. La redundancia se resuelve por software.")
    E.B(doc, ["**Búfer local del conector** para no perder lecturas si el bus o Docker no están disponibles. Se comprobó en un corte real del 22/11/2026, con 576 mensajes reenviados sin pérdidas.",
              "**Mensajes retenidos** en el bus, de modo que un servicio que arranca recibe al instante el último valor de cada tag.",
              "**Reinicio automático** de los contenedores y de la tarea programada del conector si fallan.",
              "**Lago antes que historian.** Todo mensaje se escribe en el lago antes de procesarlo, de modo que el historian se puede reconstruir."])

    E.H(doc, "6. Verificación de las interfaces")
    E.P(doc, f"La interfaz de captura se ha verificado con una prueba de {V['duracion_min']:.0f} minutos ({VER.name}) mientras el conector funcionaba como tarea programada.")
    nombres = {"REQ-0010": "Periodo de 1 s con desviación máxima de 0,2 s", "REQ-0011": "RPM cada 2 s", "REQ-0012": "Señales lentas cada 5 s",
               "REQ-0082": "Calidad y coherencia en cada muestra", "REQ-0090": "Formato del mensaje", "REQ-0091": "Lago e historian completos",
               "REQ-0110": "Consumo de CPU y memoria", "REQ-0120": "Solo interfaz local"}
    rec, alm = V["recursos"], V["almacenamiento"]
    datos = {"REQ-0010": f"desviación máxima {max(x['desv_max'] for x in V['tags'].values() if x['desv_max'] is not None):.3f} s".replace(".", ","),
             "REQ-0011": f"periodo máximo {V['tags']['PC1.FAN1.rpm']['periodo_max']:.2f} s".replace(".", ","),
             "REQ-0012": f"periodo máximo {max(x['periodo_max'] for t, x in V['tags'].items() if x['desv_max'] is None and t != 'PC1.FAN1.rpm'):.2f} s".replace(".", ","),"REQ-0082": "ninguna muestra con error", "REQ-0090": f"{V['formato_incorrecto']} mensajes mal formados",
             "REQ-0091": f"{alm['mensajes_bus']} mensajes, {sum(x['perdidas_seq'] for x in V['tags'].values())} pérdidas",
             "REQ-0110": (f"CPU del gemelo {rec['cpu_gemelo_pct']:.2f} %, total {rec['cpu_total_pct']:.2f} %, memoria {rec['mem_total_con_wsl_mb'] / 1024:.2f} GB" if "cpu_gemelo_pct" in rec
                          else f"CPU {rec['cpu_total_pct']:.1f} %, memoria {rec['mem_total_con_wsl_mb'] / 1024:.2f} GB").replace(".", ","),
             "REQ-0120": "puertos 1883 y 8086 solo en 127.0.0.1"}
    E.T(doc, ["Requisito", "Qué se comprueba", "Medida", "Resultado"],
        [[k, nombres[k], datos[k], "Cumple" if v else "No cumple"] for k, v in V["veredicto"].items()],
        [2.2, 6.0, 5.6, 2.6], pie=pie("Verificación de la interfaz de captura"), tam=8.4)

    doc.add_page_break()
    E.bibliografia(doc, ["guia", "mqtt", "mosquitto", "influx", "iso8601", "lhm", "powrprof", "ecoqos", "nist80207"], "7. Bibliografía")
    E.H(doc, "Anexo A. Fichas de tag")
    E.P(doc, "Cada ficha sigue la plantilla del anexo 10.2 de la guía.")
    for t in I["tags"]:
        ficha(doc, t)
    doc.save(OUT)
    return OUT


if __name__ == "__main__":
    construir()
    E.TITULOS_PREVIOS[:] = [t for t in E.TITULOS if t[0] <= 2]
    construir({t: "00" for _, t in E.TITULOS})
    pag = E.paginas_de_titulos(OUT)
    print(construir(pag))
    print("Titulos sin pagina", [t for _, t in E.TITULOS if t not in pag])
