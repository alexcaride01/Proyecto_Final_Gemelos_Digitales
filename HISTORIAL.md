# Historial del proyecto

El desarrollo se fue apuntando a lo largo del proyecto, día a día. Este repositorio se creó al terminarlo, el 01/12/2026, y los commits agrupan el trabajo por fases con la fecha real de subida. Las fechas de este historial son las del trabajo.

## Cronología

### 02/09/2026, Planteamiento

- Borrador de la Sesión 01 (S01_Borrador_Gemelo_Caride_Alex.pdf) con el objetivo, el criterio de éxito, los datos, el modelo RC y el cierre del bucle. El profesor da el visto bueno al planteamiento.

### 11/11/2026, Fase 0, viabilidad

- Equipo confirmado, Lenovo IdeaPad Slim 3 15IRH10 con i7-13620H y sin gráfica dedicada.
- Temperatura, potencia y frecuencia legibles con LibreHardwareMonitor 0.9.6 y el controlador PawnIO 2.2.0. RPM del ventilador 1 por la WMI de Lenovo.
- Caso A (mover los ventiladores) y caso B (perfiles de Lenovo) descartados. Caso C validado, con el límite al 60 % la potencia baja un 30 % y la temperatura empieza a bajar en 8 a 12 s.
- CONOPS v0.1.

### 18/11/2026, Maqueta, requisitos y diseño

- Inventario del equipo y maqueta digital v0.1 (34 elementos, 9 sistemas, tags, relaciones térmicas, as-built).
- SRS v0.1 a v0.4. De 45 requisitos a 36 activos y estudio preliminar por simulación para fijar los valores (objetivo de 90 °C, margen de 2 °C, mínimo del 60 %).
- SDD v0.1, arquitectura híbrida con conector y vigilante nativos y el resto en Docker Compose (Mosquitto, InfluxDB, registrador).
- Ensayo de carga larga de 10 min, meseta de 66-67 °C con 21,5 W y sin throttling.

### 22/11/2026, Fase 1, captura, y Fase 2, modelo

- Plataforma en Docker, conector con valor, calidad y coherencia (V, Q, K), tarea programada y búfer local. Prueba de captura de 30 min sin pérdidas, tras limitar la memoria de WSL2.
- Ensayo por escalones. Hallazgo, al empezar una carga intensa la plataforma da un turbo de 35-47 W y el chip llega a 94 °C, donde el firmware frena la frecuencia.
- ICD v0.1. MOD-001 v1.0, circuito RC de tres nodos con presupuesto de turbo y observador de Kalman. En transitorios mejora a la persistencia en un 56 %.
- Ensayos de validación V1 y V2. La batería no explica la falta de turbo del 18/11, la causa es la intensidad de la carga.
- Inicio de la Fase 3, lista de acceso del bus, escritura del límite en el conector, servicios del modelo y del control y vigilante con vuelta a fábrica.

### 24/11/2026, Fase 3, cierre del bucle, y servicios

- bc1 falla porque powercfg se cuelga con la CPU saturada. Se pasa a la API de energía y a prioridad alta.
- bc2 sin efecto. La caracterización del actuador descubre que el procesador híbrido tiene un estado máximo por clase de núcleo y solo se escribía una. Se escriben las tres y se calibra MOD-001 v1.1.
- bc3 oscila y se corrige mirando el pico previsto. bc4 funciona, 75 °C con la carga que llegaba a 95 °C.
- Primer experimento A/B, 79 s de freno de fábrica frente a 0 s con el gemelo y un 16 % menos de trabajo.
- Servicios de alertas, diagnóstico y escenarios, simulador con ventilador virtual y cuadro de mando, primero en Flet y después en 3D con React y three.js.
- Operación (arranque, parada, copia y restauración), matriz de verificación, presentación, prueba de reinicio y arranque automático al iniciar sesión.

### 25/11/2026, Cuadro de mando

- Banda de error, explicación de cada orden, temperatura sin el gemelo, temperatura por núcleo y repetición de episodios.
- bc5 toca el freno 4 s porque la escena 3D carga la gráfica integrada, que comparte chip con la CPU. bc6 sin el cuadro de mando lo confirma. Se añade el modo ligero.

### 26/11/2026, Mejora del control y A/B definitivo

- Tabla de escalones con un primer escalón al 99 %, que ya quita el turbo con menos pérdida. MOD-001 v1.2 con la potencia de la gráfica integrada. Mantenimiento predictivo de la refrigeración.
- A/B repetido. abB2 tiene 38 s de freno por una lectura del límite que llegaba tarde (se corrige), abB3 tiene 2 s (se actúa por el pico a 30 s) y abB4 queda en 0 s con un 11,5 % menos de trabajo.
- 36 de 36 requisitos verificados. bc7 con el cuadro de mando abierto en modo ligero, 0 s a 90 °C o más.

### 01/12/2026, Revisión con la rúbrica y repositorio

- Fuentes en figuras y tablas, bibliografía, glosario común, trazabilidad completa, principios de diseño, comportamiento ante desconexión y ficha del modelo de diagnóstico.
- Paquete de instalación con perfil sim, probado en una instalación limpia aparte (13 de 13 comprobaciones).
- 125 pruebas automáticas con pytest. Corrección del contexto de las órdenes del control que destaparon.
- Documentos ajustados a la extensión de la guía y corrección de las tablas de versiones del CONOPS, la SRS y el modelo.
- Creación de este repositorio y subida del proyecto por fases.

### 02/12/2026, Mejoras finales

- Avisos de Windows cuando el gemelo limita o suelta el procesador y con las alertas importantes, desde el servidor del cuadro de mando.
- Estrategia predictiva del control, que elige con el modelo el límite más alto seguro. Comparada con las reglas en el perfil del A/B, no mejora, porque en este equipo lo único que cuenta es quitar el turbo. Se conserva como opción y el control sigue por reglas.
- A/B con carga real, una codificación de vídeo con ffmpeg. 39 s de freno de fábrica frente a 0 s con el gemelo y un 11,7 % más de tiempo, un 4 % en la codificación larga y un 27 % en las ráfagas cortas.
- Recalibración automática semanal del modelo con el uso real. Solo propone una versión si predice mejor y nunca la adopta sola, la aprueba el administrador con su PIN. La primera ejecución no propuso nada.

### 07/12/2026, Exposición

- Presentación reducida a 7 diapositivas para una exposición de 7 minutos con la demostración incluida (docs/Presentacion_Gemelo_Termico_Caride_Alex.pptx). El generador conserva la versión completa de 14 diapositivas con la opción --completa.

### 08/12/2026, Revisión antes de la entrega

- Las tablas de control de versiones del SDD, la ICD, el modelo y la operación no mostraban su última versión (una fila anidada en la anterior), y las portadas del CONOPS y la SRS tenían una versión o una fecha antiguas. Corregido y cubierto por una prueba automática nueva que compara la portada con el control de versiones.

## Versiones de los documentos

Cada documento se genera con su script de docs/fuentes y lleva su propia tabla de control de versiones, de la que sale esta lista.

### Concepto de operación

| Versión | Fecha | Cambios |
|---|---|---|
| 0.1 | 11/11/2026 | Primera versión tras la Fase 0. El actuador pasa a ser el límite del procesador y se añade un simulador. |
| 0.2 | 18/11/2026 | Señales del SSD, de la memoria SODIMM y de la batería a partir de la maqueta digital v0.1. |
| 0.3 | 18/11/2026 | Valores del estudio por simulación (SRS v0.2), objetivo de 90 °C, mínimo del 60 %, política con batería. |
| 0.4 | 18/11/2026 | Ensayo de carga larga, margen de 2 °C, pérdida admisible del 20 % y error comparado en transitorios. |
| 0.5 | 22/11/2026 | R-01 revisado, con una carga intensa el turbo lleva el chip a 94-95 °C y el gemelo sí tiene que actuar. |
| 0.6 | 24/11/2026 | Evento de throttling a 94 °C o más, donde actúa el freno del firmware (SRS v0.6). |
| 0.7 | 26/11/2026 | Tabla de escalones 100, 99, 90, 80, 70 y 60 %, actuación por el pico a 30 s y tendencia de la refrigeración (SRS v0.8). |
| 0.8 | 01/12/2026 | Revisión con la rúbrica. Lazo de retorno y madurez explícitos, contraste con el profesor, glosario común, fuentes, bibliografía y cuerpo de 10 páginas como mucho (se quitan el catálogo de señales y la arquitectura, que están en la ICD y el SDD). SRS v0.9. |

### Especificación de requisitos (SRS)

| Versión | Fecha | Cambios |
|---|---|---|
| 0.1 | 18/11/2026 | Primera versión con 45 requisitos, derivada del CONOPS v0.2 y de la maqueta digital v0.1. |
| 0.2 | 18/11/2026 | Agrupa requisitos afines, que pasan de 45 a 36 activos (9 retirados por fusión, sin reutilizar sus identificadores). Da valores provisionales a los puntos abiertos a partir de un estudio por simulación con el modelo térmico ajustado a los datos de la Fase 0 (anexo A). |
| 0.3 | 18/11/2026 | Incorpora los cambios del documento de diseño v0.1. REQ-0121 incluye el vigilante como proceso nativo, REQ-0110 limita la memoria a 2 GB incluida la máquina virtual de WSL2 y TBD-05 queda decidido con el bus MQTT, InfluxDB, SQLite y el lago JSONL. |
| 0.4 | 18/11/2026 | Incorpora el ensayo de carga larga (anexo B), que valida el modelo con datos no usados al calibrarlo y confirma R-01. El estudio del anexo A se repite con el modelo recalibrado, lo que añade un margen de actuación de 2 °C y eleva la pérdida de rendimiento admisible al 20 %. REQ-0021 se precisa para comparar con las predicciones ingenuas en los transitorios. |
| 0.5 | 22/11/2026 | Revisa R-01 con los ensayos del 22/11 (con una carga intensa hay turbo y freno térmico a 94-95 °C) y remite al documento del modelo MOD-001, que sustituye al modelo de dos nodos y cumple REQ-0021 en los transitorios. Referencias al CONOPS v0.5. |
| 0.6 | 24/11/2026 | REQ-0140 y TBD-04 definen el evento de throttling como una temperatura del paquete de 94 °C o más, donde actúa el freno térmico del firmware. La definición anterior, 2 °C de TjMax o menos (98 °C), no se alcanzaba nunca porque el firmware frena antes. REQ-0031 exige además que el pico previsto con el límite subido quede por debajo del umbral de restitución, para que el turbo no vuelva a calentar el chip. Referencias al CONOPS v0.6. |
| 0.7 | 24/11/2026 | REQ-0110 separa el consumo de CPU propio del gemelo (procesos nativos y contenedores de sus servicios, menos del 3 %) del total con la plataforma de contenedores (menos del 4 %). La medida con todos los servicios dio un 0,55 % para el gemelo y un 2,81 % para Docker Desktop y WSL2, un consumo fijo de la plataforma que el diseño del gemelo no puede reducir. El límite de memoria de 2 GB no cambia. REQ-0121 pasa a verificarse por inspección, porque la instalación en una segunda máquina queda fuera del alcance. |
| 0.8 | 26/11/2026 | REQ-0030 y REQ-0031 bajan y suben el límite por la tabla de escalones 100, 99, 90, 80, 70 y 60 % en lugar de escalones del 10 %. El primer escalón al 99 % ya quita el turbo, que es lo que lleva el chip al freno, con mucha menos pérdida de rendimiento. REQ-0030 actúa por la temperatura máxima prevista en los próximos 30 s y no solo por la de los 30 s. TBD-06 queda decidido. |
| 0.9 | 01/12/2026 | Revisión con la rúbrica de la asignatura. Los 36 requisitos activos pasan al estado verificado según la matriz de verificación v0.3 y las tablas muestran el estado de cada uno, como pide la plantilla 10.1. TBD-09 queda decidido con el experimento A/B (pérdida del 11,5 %). REQ-0121 vuelve a verificarse por prueba, con una instalación limpia desde el paquete. Se añaden la fuente de cada figura y tabla y la bibliografía, y la tabla de versiones vuelve a mostrar de la 0.5 en adelante, que se perdían por un error del generador. Referencias al CONOPS v0.8. |
| 0.10 | 02/12/2026 | REQ-0030 y REQ-0031 admiten la estrategia predictiva del control como alternativa a la tabla de escalones. |

### Documento de diseño (SDD)

| Versión | Fecha | Cambios |
|---|---|---|
| 0.1 | 18/11/2026 | Primera versión, derivada del CONOPS v0.3, de la SRS v0.3 y de la maqueta digital v0.1. Cierra el punto abierto TBD-05. |
| 0.2 | 24/11/2026 | Recoge lo aprendido al cerrar el bucle. Decisiones D-14 (escritura por la API de energía en las tres clases de núcleo), D-15 (prioridad alta), D-16 (temas propios del activo virtual), D-17 (elección del actuador), D-18 (relanzamiento del vigilante) y D-19 (diagnóstico, alertas y escenarios en un solo contenedor por consumo de CPU). D-09 pasa a un cuadro de mando 3D en React servido por un proceso nativo. Referencias a la SRS y al CONOPS v0.6. |
| 0.3 | 25/11/2026 | Decisión D-20 sobre las mejoras del cuadro de mando (temperatura sin el gemelo calculada por el modelo, temperatura por núcleo en una sola señal, contexto de cada orden del control y repetición de episodios del historian). |
| 0.4 | 26/11/2026 | Decisiones D-21 (tabla de escalones del límite con el primer escalón al 99 %) D-22 (mantenimiento predictivo de la refrigeración en el diagnóstico) y D-23 (realimentación del límite caducada). El modelo pasa a la v1.2 con la potencia de la gráfica integrada. Referencias a la SRS v0.8. |
| 0.5 | 01/12/2026 | Revisión con la rúbrica de la asignatura. Nuevo apartado 3.2 con los principios de la guía aplicados (orientación a servicios, un único conector por sistema externo, lago de datos antes del procesamiento, mínimo privilegio, calidad del dato y separación de entornos). Fuente de cada figura y tabla, remisión al glosario común y bibliografía. Se quita la tabla histórica de cambios a la SRS v0.3 y se actualizan los riesgos. Referencias al CONOPS v0.8 y a la SRS v0.9. |
| 0.6 | 02/12/2026 | Decisiones D-24, avisos de Windows desde el servidor del cuadro de mando, D-25, estrategia predictiva del control elegible, y D-26, recalibración automática del modelo con aprobación del administrador. |

### Especificación de interfaces (ICD)

| Versión | Fecha | Cambios |
|---|---|---|
| 0.1 | 22/11/2026 | Primera versión, tras implementar y verificar la captura de la Fase 1. |
| 0.2 | 24/11/2026 | Todas las interfaces implementadas. IF-01 escribe el límite con la API de energía en las tres clases de núcleo, IF-06 pasa a un cuadro de mando 3D con WebSocket y se añade IF-07 para el simulador. Nuevos flujos MSG-08 a MSG-11 y cuatro tags de salida del gemelo. |
| 0.3 | 25/11/2026 | Mejoras del cuadro de mando. Tag PC1.CPU.cores.temperature (temperatura de cada núcleo cada 2 s), tag GD.PC1.temperature.sin_gemelo (lo que habría sin el gemelo), MSG-12 con el contexto de cada orden del control e IF-06 con la repetición de episodios del historian. |
| 0.4 | 26/11/2026 | Tags GD.PC1.diag.mantenimiento (mantenimiento predictivo de la refrigeración) y GD.PC1.temperature.max30 (pico previsto en 30 s, usado por el control), y PC1.GPU.load y PC1.CPU.load como entradas del modelo v1.2. |
| 0.5 | 01/12/2026 | Revisión con la rúbrica de la asignatura. Nuevos apartados 3.4, comportamiento ante la desconexión del activo y de cada enlace, y 3.5, suscripción y acceso a los históricos. Fuente de cada figura y tabla y bibliografía. Referencias a la SRS v0.9 y al SDD v0.5. |
| 0.6 | 02/12/2026 | Tag GD.PC1.temperature.max30.limites para la estrategia predictiva del control y estrategia en MSG-07. IF-06 con los avisos de Windows y la recalibración del modelo. |

### Modelo térmico MOD-001

| Versión | Fecha | Cambios |
|---|---|---|
| 0.1 | 22/11/2026 | Primera versión. Modelo v1.0 calibrado con el ensayo por escalones y validado con 6 conjuntos de datos no usados al calibrar. |
| 0.2 | 24/11/2026 | Versión v1.1 del modelo con la ley del límite medida al cerrar el bucle (apartado 3.5), la memoria de la demanda, el pico previsto al subir el límite y la previsión con el ventilador virtual al máximo. Validación en bucle cerrado con el experimento A/B (apartado 6.4). |
| 0.3 | 25/11/2026 | Estimación de la temperatura sin el gemelo (fantasma, apartado 6.5), que el servicio del modelo publica para el cuadro de mando, validada con el experimento A/B. |
| 0.4 | 26/11/2026 | Versión v1.2 del modelo con la potencia de la gráfica integrada y la memoria del pico de potencia al limitar (apartado 6.6), validada con las pruebas de bucle cerrado bc4, bc5 y bc6. |
| 0.5 | 01/12/2026 | Revisión con la rúbrica de la asignatura. Nuevo apartado 8 con la jerarquía de modelos, la ficha del modelo de diagnóstico de la refrigeración (MOD-002) ligado a sus modos de fallo y el encapsulado para su reutilización. Fuente de cada figura y tabla y bibliografía. Referencias a la SRS v0.9, al SDD v0.5 y a la ICD v0.5. |
| 0.6 | 02/12/2026 | El servicio publica también el pico previsto con cada límite de la tabla, para la estrategia predictiva del control, y recalibración automática semanal con aprobación (apartado 8). |

### Operación, despliegue y sostenimiento

| Versión | Fecha | Cambios |
|---|---|---|
| 0.1 | 24/11/2026 | Primera versión, con los procedimientos probados el 24/11/2026. |
| 0.2 | 01/12/2026 | Revisión con la rúbrica de la asignatura. El calendario de sostenimiento asigna un responsable a cada tarea y distingue las automáticas, la revalidación tiene responsable y criterio de aceptación, se añade el procedimiento de instalación con el perfil sim y su prueba (apartado 3.1) y se añaden un glosario de operación y la bibliografía. La política de actualizaciones exige pasar las pruebas automáticas y separa los entornos. |
| 0.3 | 02/12/2026 | Avisos de Windows (apartado 4) y recalibración automática del modelo con aprobación (apartados 6.4 y 6.5). |

### Verificación y pruebas

| Versión | Fecha | Cambios |
|---|---|---|
| 0.1 | 24/11/2026 | Primera versión, con la verificación de la captura, el actuador, el vigilante y las primeras pruebas de bucle cerrado. |
| 0.2 | 24/11/2026 | Incorpora el experimento A/B, los servicios de alertas, diagnóstico y escenarios, el simulador con ventilador virtual y el cuadro de mando. Quedan 7 requisitos en parte y 1 pendiente, que se cierran el 24 y el 26/11 hasta los 36 cumplidos. |
| 0.3 | 01/12/2026 | Revisión con la rúbrica de la asignatura. El cuerpo se reduce a 6 páginas como orienta la guía, con la matriz compacta y un resumen de las pruebas, y el detalle pasa a los anexos A (evidencias) y B (pruebas, con la instalación desde el paquete y las pruebas automáticas). REQ-0121 pasa a verificarse por prueba. El apartado 6 pasa a analizar las limitaciones que siguen abiertas aunque todos los requisitos se cumplan, con una acción, un responsable y un plazo para cada una. Se añaden la fuente de cada figura y tabla y la bibliografía. Referencias a la SRS v0.9, al SDD v0.5, a la ICD v0.5 y al documento del modelo v0.5. |
| 0.4 | 02/12/2026 | A/B con carga real (codificación de vídeo con ffmpeg) y comparación de la estrategia predictiva del control con las reglas. La limitación de la carga sintética pasa a la de las ráfagas cortas. Recalibración automática y error en el uso diario real. Referencias a la SRS v0.10, al SDD v0.6, a la ICD v0.6, al documento del modelo v0.6 y al de operación v0.3. |

### Maqueta digital

| Versión | Fecha | Cambios |
|---|---|---|
| 0.1 | 18/11/2026 | Primera versión de la maqueta estructural (JSON) y de su documento. |
| 0.2 | 01/12/2026 | Documento con el modelo 3D en glTF, la calibración en el as-built, el uso en los servicios y la lista completa de elementos en un anexo. El fichero de la maqueta no cambia. |

## Versiones del modelo MOD-001

| Versión | Fecha de calibración | Novedad |
|---|---|---|
| v1.0 | 22/11/2026 | Circuito RC de tres nodos, presupuesto de turbo de la plataforma y observador de Kalman, calibrado con el ensayo por escalones |
| v1.1 | 24/11/2026 | Ley del límite medida en la caracterización del actuador (sin turbo por debajo del 100 %) y memoria de la demanda |
| v1.2 | 26/11/2026 | Potencia de la gráfica integrada, memoria del pico de potencia y guarda ante la realimentación caducada |
