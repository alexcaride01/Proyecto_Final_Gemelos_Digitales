# Genera el documento de operación, despliegue y sostenimiento (pasos 8 y 9 de la guía) con los resultados reales de
# las pruebas de copia y restauración y de la comprobación de la instalación.
# Uso. python docs/fuentes/generar_operacion.py (tres pasadas para el índice)
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generar_conops as E  # noqa: E402

from docx import Document  # noqa: E402
from docx.shared import Cm, Pt  # noqa: E402

DOCS = E.DOCS
RAIZ = DOCS.parent
OUT = DOCS / "Operacion_Gemelo_Termico_Caride_Alex.docx"
VERSION = "0.3"
NUM = [0]
REST = sorted((DOCS / "verificacion").glob("prueba_restauracion_*.json"))
E.ETIQUETAS.update({"Diaria": (E.CIAN_CLARO, E.CIAN_OSC), "Semanal": ("FEF9C3", "854D0E"), "Mensual": (E.NARANJA_CLARO, "9A3412"),
                    "Tras mantenimiento": (E.ROJO_CLARO, "991B1B"), "Nativo": ("F1F5F9", E.NAVY), "Contenedor": (E.CIAN_CLARO, E.CIAN_OSC)})


def pie(t):
    NUM[0] += 1
    return f"Tabla {NUM[0]}. {t}"


def construir(paginas=None):
    NUM[0] = 0
    E.TITULOS.clear()
    rest = json.loads(REST[-1].read_text(encoding="utf-8")) if REST else None
    doc = Document()
    E.estilo_base(doc)
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.3)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    E.cabecera_y_pie(sec, f"OPS  ·  Gemelo digital térmico  ·  v{VERSION}")
    E.portada(doc, DOCS / "figuras" / "barra_termica.png", titulo="Operación, despliegue y sostenimiento", sigla="OPS",
              lema="Cómo se instala, se arranca, se para, se copia y se mantiene fiel el gemelo a lo largo del tiempo",
              version=f"{VERSION}, 2 de diciembre de 2026", paso="8 y 9 de 9, despliegue y sostenimiento")
    p = doc.add_paragraph()
    r = p.add_run("Control de versiones")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), E.rgb(E.NAVY)
    E.T(doc, ["Versión", "Fecha", "Cambios"], [["0.1", "24/11/2026", "Primera versión, con los procedimientos probados el 24/11/2026."],
                                              ["0.2", "01/12/2026", "Revisión con la rúbrica de la asignatura. El calendario de sostenimiento asigna un responsable a cada tarea y distingue las automáticas, la revalidación tiene responsable y criterio de aceptación, se añade el procedimiento de instalación con el perfil sim y su prueba (apartado 3.1) y se añaden un glosario de operación y la bibliografía. La política de actualizaciones exige pasar las pruebas automáticas y separa los entornos.",
                                              ["0.3", "02/12/2026", "Avisos de Windows (apartado 4) y recalibración automática del modelo con aprobación (apartados 6.4 y 6.5)."]]], [2.0, 2.6, 11.8])
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    r = p.add_run("Índice")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(13), E.rgb(E.NAVY)
    E.borde_parrafo(p._p, color=E.CIAN, sz=12, space=4)
    E.indice(doc, paginas or {})
    doc.add_page_break()

    E.H(doc, "1. Introducción")
    E.P(doc, "El presente documento recoge la parte de operación del gemelo digital de la gestión térmica del portátil PC1. Corresponde al paso 8 de la guía, infraestructura, despliegue y operación, y a la parte de sostenimiento del paso 9. Describe dónde se ejecuta cada componente, cómo se instala en otra máquina, cómo se arranca y se para, cómo se hacen y se comprueban las copias de seguridad y el plan para que el gemelo siga siendo fiel al activo con el tiempo.")
    E.P(doc, "Todos los procedimientos están automatizados con scripts de src/infra y se han probado sobre el activo real el 24/11/2026. Los tiempos y resultados que aparecen en el documento son los medidos en esas pruebas.")
    E.cifras(doc, [("18 s", "arranque completo", E.CIAN_OSC), ("13 s", "parada ordenada", E.NAVY),
                   (f"{rest['influx_restauracion_s']:.1f} s".replace(".", ",") if rest else "--", "restauración de InfluxDB", "166534"),
                   ("0", "datos perdidos al reiniciar el bus", E.NARANJA)])

    E.H(doc, "2. Componentes desplegados")
    E.P(doc, "El gemelo sigue la arquitectura híbrida del documento de diseño. El conector y el vigilante son procesos nativos de Windows porque necesitan acceso directo al hardware y a la API de energía. El resto de servicios se ejecutan en contenedores orquestados con un único fichero, docker-compose.yml. El cuadro de mando es un servidor local en Python que sirve la interfaz web compilada. Todo escucha solo en 127.0.0.1.")
    E.T(doc, ["Unidad", "Componente", "Ejecución", "Arranque"],
        [["UD-01", "Conector (lectura y único escritor ordinario)", "Nativo", "Tarea GemeloTermico-Conector al iniciar sesión, prioridad alta"],
         ["UD-02", "Vigilante (vuelta a fábrica)", "Nativo", "Tarea GemeloTermico-Vigilante de SYSTEM al arrancar y cada minuto si se ha parado"],
         ["UD-03 a UD-05", "Bus Mosquitto, InfluxDB y registrador", "Contenedor", "docker compose, reinicio automático"],
         ["UD-06 y UD-08", "Modelo y control", "Contenedor", "docker compose, código montado de solo lectura"],
         ["UD-07, UD-09 y UD-10", "Diagnóstico, alertas y escenarios", "Contenedor", "Un solo contenedor gd-usuario, un hilo por servicio (D-19)"],
         ["UD-11", "Simulador con ventilador virtual", "Contenedor", "Solo con el perfil sim, src/infra/modo_sim.py"],
         ["UD-12", "Cuadro de mando 3D", "Nativo", "src/dashboard/servidor.py en la dirección 127.0.0.1, puerto 8550"]],
        [2.4, 5.6, 2.6, 5.8], pie=pie("Dónde se ejecuta cada componente"), tam=8.6)

    E.H(doc, "3. Instalación en otra máquina")
    E.P(doc, "La instalación se hace con src/infra/instalar.ps1. Con la opción -Comprobar revisa los requisitos sin cambiar nada, y sin ella instala el gemelo completo. Hay que ejecutarlo como administrador porque registra las tareas programadas del conector y del vigilante.")
    E.T(doc, ["Paso", "Qué hace", "Detalle"],
        [["Requisitos", "Comprueba el equipo", "Windows de 64 bits, Python 3.12, Docker Desktop con WSL2, LibreHardwareMonitor 0.9.6 en tools y el controlador PawnIO 2.2.0"],
         ["1", "Entorno de Python", "Crea .venv e instala las versiones fijadas de requirements.txt"],
         ["2", "Credenciales", "Genera config/.env con contraseñas aleatorias, los usuarios y la ACL del bus y el PIN del administrador, sin imprimir ninguno"],
         ["3", "Contenedores", "Construye las imágenes y levanta la plataforma y los servicios"],
         ["4", "Tareas", "Registra las tareas del conector y del vigilante"],
         ["5", "Arranque", "Arranca el gemelo y muestra su estado"]],
        [2.4, 3.6, 10.4], pie=pie("Pasos del instalador"), tam=8.6)
    E.P(doc, "La comprobación en el equipo de desarrollo dio todos los requisitos correctos (docs/verificacion/comprobacion_instalacion_20261124.txt).")
    E.H(doc, "3.1 Instalación en una máquina sin los sensores de PC1", 2)
    E.P(doc, "En otra máquina no están los sensores del portátil, así que el gemelo se instala con el activo virtual. El procedimiento tiene tres piezas.")
    E.T(doc, ["Paso", "Dónde", "Qué hace"],
        [["Empaquetar", "Equipo de desarrollo", "src/infra/empaquetar.py crea data/paquetes/gemelo_termico_AAAAMMDD_HHMM.zip (0,8 MB) con el código, la interfaz compilada, los modelos, la maqueta, el fichero de orquestación, un manifiesto con la suma SHA-256 de cada fichero e INSTALAR.txt. No lleva credenciales, datos, entorno de Python ni herramientas"],
         ["Instalar", "Máquina de destino", "Con Docker Desktop y Python 3.12, instalar.ps1 -Perfil sim comprueba los requisitos, crea el entorno de Python, genera credenciales, usuarios, ACL y PIN nuevos, construye las imágenes y levanta la plataforma, los servicios, el simulador y el cuadro de mando. No pide administrador ni registra tareas. Con -Proyecto se usa otro nombre de proyecto, de red y de imagen de Docker"],
         ["Comprobar", "Máquina de destino", "src/verificacion/prueba_instalacion.py comprueba la integridad del paquete, los contenedores, las señales con V, Q, K y marca UTC, el modelo, los latidos, el cuadro de mando, un escenario, el bucle cerrado sobre el activo virtual, el lago y el historian, y guarda el veredicto de REQ-0121 en docs/verificacion"]],
        [2.4, 3.2, 10.8], pie=pie("Instalación en otra máquina con el perfil sim"), tam=8.4)
    E.P(doc, "La prueba se hizo el 01/12/2026 sin otra máquina disponible, en una carpeta y un proyecto de Docker aparte del mismo equipo, con el gemelo real parado y el límite al 100 %. La instalación tardó 94 s y la prueba superó las 13 comprobaciones (docs/verificacion/prueba_instalacion_20261201_1202.json). Al terminar se eliminaron la carpeta, los contenedores, los volúmenes y las imágenes de prueba y se volvió a arrancar el gemelo real. Queda repetirla en una máquina física distinta con el mismo paquete.")
    E.recuadro(doc, "Dependencias que no instala el script", "LibreHardwareMonitor y PawnIO se instalan a mano desde sus webs oficiales porque PawnIO es un controlador del núcleo firmado y su instalación debe confirmarla el usuario. Node.js solo hace falta para volver a compilar la interfaz, que ya se entrega compilada en src/dashboard/web/dist. Para compilarla se usa la versión portátil v22.23.4 en tools/node.")

    E.H(doc, "4. Arranque y parada")
    E.P(doc, "El script src/infra/gemelo.ps1 reúne las tres operaciones habituales y no necesita administrador.")
    E.T(doc, ["Orden", "Secuencia", "Resultado medido"],
        [["arrancar", "Docker Desktop si está cerrado (espera hasta 3 min a que responda), plataforma y servicios con docker compose, tarea del conector y cuadro de mando. Al final muestra el estado de cada pieza y el límite", "18 s hasta tener todos los servicios en marcha. El conector reenvió 348 mensajes guardados en su búfer mientras el bus estaba parado"],
         ["parar", "Cuadro de mando, control (deja el límite al 100 % al recibir la señal de parada), conector (también deja el 100 %) y por último la plataforma", "13 s, con el límite al 100 % en las tres clases de núcleo al terminar"],
         ["estado", "Contenedores, latidos del conector, el vigilante, el control y el simulador, límite actual y cuadro de mando", "Inmediato"]],
        [2.2, 7.6, 6.6], pie=pie("Operaciones de src/infra/gemelo.ps1"), tam=8.6)
    E.P(doc, "El vigilante no se para nunca con estos scripts. Es la red de seguridad del gemelo y, si el control o el conector dejan de emitir latido con el límite por debajo del 100 %, lo devuelve al valor de fábrica en menos de 4 s.")
    E.P(doc, "Mantenimiento predictivo. El diagnóstico guarda cada resistencia térmica medida en carga sostenida en data/diagnostico/resistencias.jsonl y estima con su tendencia la fecha en que el desvío frente al modelo llegaría al 15 %. El estado aparece en la ficha del disipador y en el cajón Sistema del cuadro de mando, y si la fecha cae dentro de 30 días llega el aviso DIA-MANTENIMIENTO. Tras una limpieza o un cambio de pasta conviene anotarlo en el historial de la maqueta y, si cambia la referencia, recalibrar. El histórico se reconstruye desde InfluxDB con src/diagnostico/historico_resistencia.py.")
    E.P(doc, "Avisos de Windows. El servidor del cuadro de mando enseña una notificación de Windows cuando el gemelo empieza a limitar el procesador o lo devuelve al 100 %, una vez por episodio, y con las alertas importantes (límite en el mínimo, mantenimiento de la refrigeración, servicio caído, vuelta a fábrica del vigilante y modelo que hay que revalidar). Como mucho avisa una vez cada 20 s y una vez por código cada 10 min. Se activan y se desactivan en el cajón Sistema del cuadro de mando y el ajuste queda en data/ihm/ajustes.json.")
    E.P(doc, "Durante una prueba de carga o la demostración el cuadro de mando debe estar en modo ligero (botón de la pluma). La gráfica integrada comparte encapsulado con la CPU y la escena 3D animada sin parar la lleva al 54 % y añade unos 6 W al paquete (11,7 W frente a 5,8 W en reposo), potencia que el modelo atribuye a la CPU. En la prueba bc5 del 25/11 eso hizo que el control subiera el límite antes de tiempo y el chip tocara el freno 4 s, y con el cuadro de mando cerrado (bc6) no ocurrió. En modo ligero la escena conserva todos sus efectos pero se dibuja a 12 fotogramas por segundo y a resolución 1x, y los paneles pierden el desenfoque de fondo, que obligaba a recomponer la página en cada fotograma. Medido el 26/11 en reposo, sobre 6,3 W con el navegador en una página de texto, el modo completo añade 11,8 W y el modo ligero 2,5 W. La prueba bc7 del 26/11, con el cuadro de mando abierto en modo ligero, terminó sin un solo segundo a 90 °C o más (máximo de 85 °C).")
    E.P(doc, "La tarea GemeloTermico-Arranque (src/infra/tarea_arranque.ps1, sin administrador) ejecuta gemelo.ps1 arrancar 60 s después de iniciar sesión y deja la salida en data/logs/arranque_gemelo.txt. Se añadió tras la prueba de reinicio del 24/11, en la que el vigilante devolvió el límite al 100 % a los 20 s del arranque pero Docker Desktop no se levantó por sí solo y el gemelo quedó sin bus, con el conector guardando los datos en su búfer local. Como todas las operaciones de gemelo.ps1 son idempotentes, la tarea no toca nada de lo que ya esté en marcha.")

    E.H(doc, "5. Copia de seguridad y restauración")
    E.P(doc, "La copia se hace con src/infra/copia_seguridad.py y se guarda en data/copias con la fecha y la hora. Incluye la base de series temporales completa, el registro de cambios del control y de alertas, los modelos de todas las versiones, la maqueta digital y la configuración con las credenciales, y opcionalmente el lago de datos. Un manifiesto guarda el tamaño y la suma SHA-256 de cada fichero.")
    if rest:
        sq = rest["sqlite"]
        E.T(doc, ["Comprobación", "Resultado"],
            [["Ficheros con la suma SHA-256 correcta", f"{rest['ficheros'] - len(rest['sumas_incorrectas'])} de {rest['ficheros']}"],
             ["Bases SQLite", "; ".join(f"{k}, " + ", ".join(f"{t} {n} filas" for t, n in v.items()) for k, v in sq.items())],
             ["Puntos restaurados en InfluxDB", f"{rest['puntos_restaurados']:,}".replace(",", ".")],
             ["Puntos en producción en ese momento", f"{rest['puntos_en_produccion_ahora']:,}".replace(",", ".") + ", la diferencia son los escritos después de la copia"],
             ["Tiempo de restauración de InfluxDB", f"{rest['influx_restauracion_s']:.1f} s".replace(".", ",")],
             ["Resultado", "Cumple" if rest["correcta"] else "No cumple"]],
            [6.4, 10.0], pie=pie("Prueba de restauración de la copia del 24/11/2026"), tam=8.6)
    E.P(doc, "La prueba se hace con src/infra/restaurar.py sin tocar el sistema en marcha. Restaura la base de series en un contenedor temporal aparte, sin puertos publicados, cuenta sus puntos y lo elimina. La restauración real, con la opción --confirmar, para antes el control para que el límite quede al 100 %, sustituye los datos actuales y vuelve a arrancar los servicios.")
    E.recuadro(doc, "Protección de las copias", "La copia contiene config/.env con las contraseñas del bus y de la base de datos y el PIN del administrador. La carpeta data/copias está excluida de git y debe guardarse en un disco cifrado o fuera del equipo. Con la opción --sin-credenciales se obtiene una copia sin secretos.")

    E.H(doc, "6. Plan de sostenimiento")
    E.H(doc, "6.1 Usuarios y roles", 2)
    E.T(doc, ["Rol", "Quién", "Permisos"],
        [["Usuario", "Cualquiera con acceso a la sesión de Windows", "Ver el cuadro de mando, pedir escenarios y pausar o reanudar el gemelo, que siempre deja el límite al 100 %"],
         ["Administrador", "El alumno, con el PIN de config/.env", "Cambiar la temperatura objetivo (70 a 95 °C) y el mínimo de seguridad (60 a 100 %). El PIN se comprueba en el servidor y nunca llega al navegador"],
         ["Servicios", "Un usuario del bus por servicio", "Lista de control de acceso mínima. Solo el control publica órdenes de límite y solo el conector escribe en el equipo, con lista blanca de 60 a 100 %"],
         ["Sistema", "Cuenta SYSTEM", "El vigilante, que solo puede escribir el 100 %"]],
        [2.6, 4.6, 9.2], pie=pie("Usuarios y roles"), tam=8.6)
    E.P(doc, "Para cambiar el PIN o las contraseñas se borra la línea correspondiente de config/.env, se vuelven a ejecutar generar_credenciales.py, crear_passwd_mosquitto.py y crear_pin_ihm.py y se reinicia el gemelo con gemelo.ps1.")
    E.H(doc, "6.2 Gestión de incidencias", 2)
    E.P(doc, "Las incidencias llegan por tres vías. El servicio de alertas reúne todas las alertas y las muestra en el cuadro de mando. El servicio de diagnóstico vigila el latido de cada servicio y escribe cada cambio de estado y cada alerta en el registro central data/logs/incidencias.jsonl. Cada servicio tiene además su registro propio en data/logs o en docker logs.")
    E.T(doc, ["Alerta o síntoma", "Significado", "Actuación"],
        [["DIA-SERVICIO", "Un servicio ha dejado de emitir latido", "Comprobar con gemelo.ps1 estado y, si es un contenedor, docker compose logs del servicio. Los contenedores se reinician solos"],
         ["VIG-RESTITUCION", "El vigilante devolvió el límite al 100 %", "Buscar en incidencias.jsonl qué servicio falló antes. El gemelo sigue en marcha con el perfil de fábrica"],
         ["ALE-MINIMO", "El límite está en el mínimo y no basta", "Revisar la refrigeración (polvo, superficie de apoyo) y considerar revalidar el modelo"],
         ["ALE-MODELO o modelo en alarma", "El error del modelo supera los 5 °C", "El control vuelve solo a fábrica. Revalidar el modelo (apartado 6.4)"],
         ["DIA-RESISTENCIA", "La resistencia térmica se aleja más de un 15 % de la del modelo", "Limpiar la refrigeración o cambiar la pasta térmica y revalidar"],
         ["DIA-MODELO", "El modelo tiene más de 30 días o ha cambiado la maqueta", "Revalidar el modelo"],
         ["Sin datos tras la suspensión", "El equipo entró en espera moderna", "Los procesos se reanudan solos. Los ensayos llaman a SetThreadExecutionState para evitarlo"]],
        [3.4, 5.2, 7.8], pie=pie("Incidencias y actuación"), tam=8.2)
    E.H(doc, "6.3 Política de actualizaciones", 2)
    E.B(doc, ["Todas las versiones están fijadas, Python en requirements.txt, la interfaz en package.json con versiones exactas y las imágenes de Docker con su etiqueta. Nada se actualiza solo.",
              "Antes de cualquier actualización se hace una copia de seguridad. Cualquier cambio de código pasa antes las pruebas automáticas (src/verificacion/ejecutar_pruebas.py, unos 5 s, sin hardware) y no se pone en servicio si falla alguna. Después de actualizar se repiten las pruebas sobre el activo de src/verificacion (captura, actuador, vigilante y servicios) y una prueba de bucle cerrado con carga corta.",
              "Los entornos están separados. El desarrollo y las demostraciones sin carga real usan el perfil sim, con su propio activo virtual y temas que nunca llegan al límite real, y una segunda instalación de prueba se hace con instalar.ps1 -Perfil sim -Proyecto nombre, con su propio proyecto, red, imagen y volúmenes de Docker. El perfil real es el de operación.",
              "Tras una actualización de Windows o de la BIOS se repite la prueba del actuador y se comprueba que el límite sigue actuando sobre las tres clases de núcleo, porque un cambio del plan de energía podría volver a dejar sin efecto el estado máximo del procesador, como ocurrió hasta el 24/11/2026.",
              "Los cambios en los requisitos se registran en la SRS con su versión y se reflejan en la matriz de verificación, que se regenera con docs/fuentes/generar_verificacion.py."])
    E.H(doc, "6.4 Revalidación del modelo", 2)
    E.P(doc, "Recalibración automática. Cada 7 días el servidor del cuadro de mando reajusta el modelo con el uso real (src/modelo/recalibrar.py) y solo propone una versión candidata si predice mejor. Llega un aviso de Windows y en el cajón Sistema se ven la comparación y los botones de aprobar y descartar, que exigen el PIN de administrador. Al aprobarla se valida con validar_mod001.py y se reinician los servicios del modelo. Para volver a la versión anterior basta con borrar la carpeta de la nueva en modelos/MOD-001 y reiniciar los servicios. El procedimiento manual que sigue queda para después de una limpieza o un cambio de pasta.")
    E.P(doc, "El modelo MOD-001 se revalida tras cada limpieza de la refrigeración o cambio de pasta térmica, cuando el diagnóstico avisa (más de 30 días, cambio de la maqueta o resistencia térmica desviada) y cuando el error en vivo supera los 3 °C de forma sostenida. El procedimiento es el siguiente.")
    E.B(doc, ["Con el cargador conectado, ensayo por escalones con src/ensayos/ensayo_escalones.py y exportación con exportar_ensayo.py.",
              "Calibración con src/modelo/calibrar.py, que genera una versión nueva en modelos/MOD-001 (por ejemplo v1.2) sin tocar las anteriores.",
              "Validación con src/modelo/validar_mod001.py sobre datos no usados al calibrar. La versión nueva se acepta si cumple REQ-0021 (error en transitorios menor de 3 °C y mejor que la persistencia y la extrapolación lineal).",
              "Reinicio de los servicios de modelo, escenarios y diagnóstico, que cargan siempre la versión más reciente. Si la nueva no se acepta se borra su carpeta y siguen usando la anterior."])
    E.P(doc, "Responsable, el administrador. La versión nueva solo se acepta si cumple REQ-0021 y una prueba de bucle cerrado corta (prueba_bucle_cerrado.py) termina sin un solo segundo a 94 °C o más. Si no, sigue en servicio la anterior y se anota el motivo en data/logs/incidencias.jsonl.")
    E.H(doc, "6.5 Calendario", 2)
    E.P(doc, "Las tareas automáticas las hace el propio gemelo y las manuales tienen un responsable. Hoy el administrador y el usuario son la misma persona, el alumno, pero los roles se mantienen separados para que otra persona pueda asumir cualquiera de ellos con este documento.")
    E.T(doc, ["Frecuencia", "Tarea", "Responsable"],
        [["Continua", "Vigilancia de latidos, alertas, vuelta a fábrica y registro de incidencias", "Gemelo (diagnóstico, alertas y vigilante)"],
         ["Diaria", "Mirar el estado y las alertas en el cuadro de mando", "Usuario"],
         ["Semanal", "Informe semanal de throttling evitado, tiempo con límite y rendimiento, los lunes a las 8 en data/informes", "Gemelo (alertas)"],
         ["Semanal", "Buscar una versión mejor del modelo con el uso real de la semana y avisar si la hay", "Gemelo (servidor del cuadro de mando)"],
         ["Cuando haya candidata", "Aprobar o descartar la versión candidata del modelo en el cajón Sistema", "Administrador"],
         ["Semanal", "Revisar el informe semanal y hacer una copia de seguridad con copia_seguridad.py", "Administrador"],
         ["Mensual", "Revalidar el modelo (apartado 6.4), probar una restauración con restaurar.py en modo prueba y revisar el estado de la refrigeración", "Administrador"],
         ["Tras mantenimiento", "Anotar el cambio en el historial de la maqueta, revalidar el modelo y repetir la prueba del actuador tras limpieza, cambio de pasta, actualización de BIOS o de Windows", "Administrador"],
         ["Tras actualizar la plataforma", "Repetir prueba_captura.py para comprobar el consumo de recursos (REQ-0110)", "Administrador"],
         ["Antes de cada cambio de código", "Pasar las pruebas automáticas con ejecutar_pruebas.py y guardar el informe", "Administrador"]],
        [3.2, 9.4, 3.8], pie=pie("Calendario de sostenimiento"), tam=8.6)
    E.H(doc, "7. Glosario de operación", 1)
    E.T(doc, ["Término", "Significado en la operación"],
        [["Clases de núcleo", "El límite se escribe en las tres clases del plan de energía. Si solo se escribe una, el turbo sigue (lección del 24/11)"],
         ["Latido", "Mensaje periódico de cada servicio. gemelo.ps1 estado lo usa para saber si un servicio está vivo"],
         ["Modo ligero", "Modo del cuadro de mando que limita la escena 3D a 12 fotogramas por segundo, obligatorio en pruebas de carga y demostraciones"],
         ["Perfil sim", "Perfil de Docker Compose con el activo virtual, que no toca el límite real"],
         ["Restitución", "Vuelta del límite al 100 % en las tres clases, la hace el vigilante o el control al pararse"],
         ["Vigilante", "Tarea de SYSTEM que restituye el 100 % si el control o el conector dejan de emitir latido. Nunca se para con gemelo.ps1"]],
        [3.6, 12.8], pie=pie("Glosario de operación"), tam=8.6)
    E.P(doc, "El resto de términos están en el glosario común, anexo A del CONOPS.")
    E.bibliografia(doc, ["guia", "docker", "influx", "ieee1012", "nist80207"], "8. Bibliografía")
    doc.save(OUT)


if __name__ == "__main__":
    construir()
    E.TITULOS_PREVIOS[:] = [t for t in E.TITULOS if t[0] <= 2]
    construir({t: "00" for _, t in E.TITULOS})
    pag = E.paginas_de_titulos(OUT)
    construir(pag)
    print(OUT)
    print("Titulos sin pagina", [t for _, t in E.TITULOS if t not in pag])
