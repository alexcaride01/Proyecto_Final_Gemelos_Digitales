# Genera HISTORIAL.md en la raíz del proyecto. Cronología del desarrollo, apuntada durante el proyecto, y todas las
# versiones de cada documento (leídas de su tabla de control de versiones, para que no se desfasen) y del modelo.
# Uso. .venv\Scripts\python.exe docs\fuentes\generar_historial.py
import json
from pathlib import Path

import docx

RAIZ = Path(__file__).resolve().parents[2]
DOCS = RAIZ / "docs"

CRONOLOGIA = [
    ("02/09/2026", "Planteamiento", [
        "Borrador de la Sesión 01 (S01_Borrador_Gemelo_Caride_Alex.pdf) con el objetivo, el criterio de éxito, los datos, el modelo RC y el cierre del bucle. El profesor da el visto bueno al planteamiento."]),
    ("11/11/2026", "Fase 0, viabilidad", [
        "Equipo confirmado, Lenovo IdeaPad Slim 3 15IRH10 con i7-13620H y sin gráfica dedicada.",
        "Temperatura, potencia y frecuencia legibles con LibreHardwareMonitor 0.9.6 y el controlador PawnIO 2.2.0. RPM del ventilador 1 por la WMI de Lenovo.",
        "Caso A (mover los ventiladores) y caso B (perfiles de Lenovo) descartados. Caso C validado, con el límite al 60 % la potencia baja un 30 % y la temperatura empieza a bajar en 8 a 12 s.",
        "CONOPS v0.1."]),
    ("18/11/2026", "Maqueta, requisitos y diseño", [
        "Inventario del equipo y maqueta digital v0.1 (34 elementos, 9 sistemas, tags, relaciones térmicas, as-built).",
        "SRS v0.1 a v0.4. De 45 requisitos a 36 activos y estudio preliminar por simulación para fijar los valores (objetivo de 90 °C, margen de 2 °C, mínimo del 60 %).",
        "SDD v0.1, arquitectura híbrida con conector y vigilante nativos y el resto en Docker Compose (Mosquitto, InfluxDB, registrador).",
        "Ensayo de carga larga de 10 min, meseta de 66-67 °C con 21,5 W y sin throttling."]),
    ("22/11/2026", "Fase 1, captura, y Fase 2, modelo", [
        "Plataforma en Docker, conector con valor, calidad y coherencia (V, Q, K), tarea programada y búfer local. Prueba de captura de 30 min sin pérdidas, tras limitar la memoria de WSL2.",
        "Ensayo por escalones. Hallazgo, al empezar una carga intensa la plataforma da un turbo de 35-47 W y el chip llega a 94 °C, donde el firmware frena la frecuencia.",
        "ICD v0.1. MOD-001 v1.0, circuito RC de tres nodos con presupuesto de turbo y observador de Kalman. En transitorios mejora a la persistencia en un 56 %.",
        "Ensayos de validación V1 y V2. La batería no explica la falta de turbo del 18/11, la causa es la intensidad de la carga.",
        "Inicio de la Fase 3, lista de acceso del bus, escritura del límite en el conector, servicios del modelo y del control y vigilante con vuelta a fábrica."]),
    ("24/11/2026", "Fase 3, cierre del bucle, y servicios", [
        "bc1 falla porque powercfg se cuelga con la CPU saturada. Se pasa a la API de energía y a prioridad alta.",
        "bc2 sin efecto. La caracterización del actuador descubre que el procesador híbrido tiene un estado máximo por clase de núcleo y solo se escribía una. Se escriben las tres y se calibra MOD-001 v1.1.",
        "bc3 oscila y se corrige mirando el pico previsto. bc4 funciona, 75 °C con la carga que llegaba a 95 °C.",
        "Primer experimento A/B, 79 s de freno de fábrica frente a 0 s con el gemelo y un 16 % menos de trabajo.",
        "Servicios de alertas, diagnóstico y escenarios, simulador con ventilador virtual y cuadro de mando, primero en Flet y después en 3D con React y three.js.",
        "Operación (arranque, parada, copia y restauración), matriz de verificación, presentación, prueba de reinicio y arranque automático al iniciar sesión."]),
    ("25/11/2026", "Cuadro de mando", [
        "Banda de error, explicación de cada orden, temperatura sin el gemelo, temperatura por núcleo y repetición de episodios.",
        "bc5 toca el freno 4 s porque la escena 3D carga la gráfica integrada, que comparte chip con la CPU. bc6 sin el cuadro de mando lo confirma. Se añade el modo ligero."]),
    ("26/11/2026", "Mejora del control y A/B definitivo", [
        "Tabla de escalones con un primer escalón al 99 %, que ya quita el turbo con menos pérdida. MOD-001 v1.2 con la potencia de la gráfica integrada. Mantenimiento predictivo de la refrigeración.",
        "A/B repetido. abB2 tiene 38 s de freno por una lectura del límite que llegaba tarde (se corrige), abB3 tiene 2 s (se actúa por el pico a 30 s) y abB4 queda en 0 s con un 11,5 % menos de trabajo.",
        "36 de 36 requisitos verificados. bc7 con el cuadro de mando abierto en modo ligero, 0 s a 90 °C o más."]),
    ("01/12/2026", "Revisión con la rúbrica y repositorio", [
        "Fuentes en figuras y tablas, bibliografía, glosario común, trazabilidad completa, principios de diseño, comportamiento ante desconexión y ficha del modelo de diagnóstico.",
        "Paquete de instalación con perfil sim, probado en una instalación limpia aparte (13 de 13 comprobaciones).",
        "125 pruebas automáticas con pytest. Corrección del contexto de las órdenes del control que destaparon.",
        "Documentos ajustados a la extensión de la guía y corrección de las tablas de versiones del CONOPS, la SRS y el modelo.",
        "Creación de este repositorio y subida del proyecto por fases."]),
    ("02/12/2026", "Mejoras finales", [
        "Avisos de Windows cuando el gemelo limita o suelta el procesador y con las alertas importantes, desde el servidor del cuadro de mando.",
        "Estrategia predictiva del control, que elige con el modelo el límite más alto seguro. Comparada con las reglas en el perfil del A/B, no mejora, porque en este equipo lo único que cuenta es quitar el turbo. Se conserva como opción y el control sigue por reglas.",
        "A/B con carga real, una codificación de vídeo con ffmpeg. 39 s de freno de fábrica frente a 0 s con el gemelo y un 11,7 % más de tiempo, un 4 % en la codificación larga y un 27 % en las ráfagas cortas.",
        "Recalibración automática semanal del modelo con el uso real. Solo propone una versión si predice mejor y nunca la adopta sola, la aprueba el administrador con su PIN. La primera ejecución no propuso nada."]),
    ("07/12/2026", "Exposición", [
        "Presentación reducida a 7 diapositivas para una exposición de 7 minutos con la demostración incluida (docs/Presentacion_Gemelo_Termico_Caride_Alex.pptx). El generador conserva la versión completa de 14 diapositivas con la opción --completa."]),
    ("08/12/2026", "Revisión antes de la entrega", [
        "Las tablas de control de versiones del SDD, la ICD, el modelo y la operación no mostraban su última versión (una fila anidada en la anterior), y las portadas del CONOPS y la SRS tenían una versión o una fecha antiguas. Corregido y cubierto por una prueba automática nueva que compara la portada con el control de versiones."]),
]

DOCUMENTOS = [("CONOPS", "Concepto de operación"), ("Requisitos", "Especificación de requisitos (SRS)"),
              ("Diseno", "Documento de diseño (SDD)"), ("Interfaces", "Especificación de interfaces (ICD)"),
              ("Modelo_MOD-001", "Modelo térmico MOD-001"), ("Operacion", "Operación, despliegue y sostenimiento"),
              ("Verificacion", "Verificación y pruebas")]
MAQUETA = [("0.1", "18/11/2026", "Primera versión de la maqueta estructural (JSON) y de su documento."),
           ("0.2", "01/12/2026", "Documento con el modelo 3D en glTF, la calibración en el as-built, el uso en los servicios y la lista completa de elementos en un anexo. El fichero de la maqueta no cambia.")]


def versiones(prefijo):
    f = next(DOCS.glob(f"{prefijo}*_Caride_Alex.docx"))
    t = [t for t in docx.Document(f).tables if t.rows[0].cells[0].text == "Versión"][0]
    return [tuple(c.text.strip() for c in r.cells[:3]) for r in t.rows[1:]]


def tabla(filas):
    lineas = ["| Versión | Fecha | Cambios |", "|---|---|---|"]
    lineas += [f"| {v} | {fe} | {c.replace('|', '/')} |" for v, fe, c in filas]
    return "\n".join(lineas)


def main():
    out = ["# Historial del proyecto", "",
           "El desarrollo se fue apuntando a lo largo del proyecto, día a día. Este repositorio se creó al terminarlo, el 01/12/2026, "
           "y los commits agrupan el trabajo por fases con la fecha real de subida. Las fechas de este historial son las del trabajo.", "",
           "## Cronología", ""]
    for fecha, titulo, puntos in CRONOLOGIA:
        out += [f"### {fecha}, {titulo}", ""] + [f"- {p}" for p in puntos] + [""]
    out += ["## Versiones de los documentos", "",
            "Cada documento se genera con su script de docs/fuentes y lleva su propia tabla de control de versiones, de la que sale esta lista.", ""]
    for prefijo, nombre in DOCUMENTOS:
        out += [f"### {nombre}", "", tabla(versiones(prefijo)), ""]
    out += ["### Maqueta digital", "", tabla(MAQUETA), ""]
    out += ["## Versiones del modelo MOD-001", "", "| Versión | Fecha de calibración | Novedad |", "|---|---|---|"]
    novedad = {"v1.0": "Circuito RC de tres nodos, presupuesto de turbo de la plataforma y observador de Kalman, calibrado con el ensayo por escalones",
               "v1.1": "Ley del límite medida en la caracterización del actuador (sin turbo por debajo del 100 %) y memoria de la demanda",
               "v1.2": "Potencia de la gráfica integrada, memoria del pico de potencia y guarda ante la realimentación caducada"}
    for p in sorted((RAIZ / "modelos" / "MOD-001").glob("v*/params.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        fe = "/".join(reversed(d.get("fecha", "").split("-")))
        out.append(f"| {d['version']} | {fe} | {novedad.get(d['version'], '')} |")
    out.append("")
    (RAIZ / "HISTORIAL.md").write_text("\n".join(out), encoding="utf-8")
    print(RAIZ / "HISTORIAL.md")


if __name__ == "__main__":
    main()
