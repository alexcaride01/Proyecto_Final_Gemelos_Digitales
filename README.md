# Gemelo digital térmico del procesador de un portátil

Proyecto final de la asignatura Empresa Inteligente y Gemelos Digitales (UIE, 4º curso, 2026-2027). Alex Caride.

El gemelo lee en tiempo real la telemetría del portátil (temperatura, potencia, carga, frecuencia y RPM del ventilador), predice con un modelo físico la temperatura del procesador 30 y 60 s por delante y, si va a llegar al freno térmico del firmware, limita el estado máximo del procesador antes de que ocurra. Si algo falla, un vigilante independiente devuelve el equipo a la configuración de fábrica.

- **Activo.** Lenovo IdeaPad Slim 3 15IRH10 con un Intel Core i7-13620H, sin gráfica dedicada.
- **Resultado central.** Con el mismo perfil de carga de 25 min, 63 s de freno térmico con el perfil de fábrica frente a 0 s con el gemelo, con un 11,5 % menos de trabajo y sin subir las RPM del ventilador. Con una aplicación real (codificación de vídeo con ffmpeg), 39 s de freno frente a 0 s y la misma tarea un 11,7 % más lenta.
- **Modelo.** MOD-001, circuito RC de tres nodos con presupuesto de turbo y observador de Kalman. Error a 30 s de 2,96 °C en los transitorios, un 57 % menos que la persistencia.
- **Verificación.** Los 36 requisitos de la especificación se cumplen, con su evidencia en docs/verificacion.
- **Sostenimiento.** Cada semana el gemelo reajusta el modelo con el uso real y solo propone la versión nueva si predice mejor. El administrador la aprueba o la descarta con su PIN, y avisa por notificaciones de Windows.

## Historial

El desarrollo se fue apuntando a lo largo del proyecto, desde la Fase 0 del 11/11/2026 hasta la revisión final del 01/12/2026 y las mejoras del 02/12/2026. Este repositorio se creó al terminarlo, así que los commits agrupan el trabajo por fases con la fecha real de subida. La cronología y todas las versiones de cada documento y del modelo están en [HISTORIAL.md](HISTORIAL.md).

## Estructura

| Carpeta | Contenido |
|---|---|
| src/captura | Conector nativo, lee los sensores y escribe el límite (lista blanca del 60 al 100 %) |
| src/control | Regla de control y vigilante con vuelta a fábrica |
| src/modelo | Modelo MOD-001, calibración, validación y servicio de predicción |
| src/alertas, src/diagnostico, src/escenarios, src/usuario | Servicios de usuario |
| src/simulador | Activo virtual con ventilador actuable |
| src/dashboard | Cuadro de mando 3D (React y three.js) y su servidor local |
| src/infra | Instalación, arranque y parada, copias y paquete de instalación |
| src/verificacion, src/ensayos | Pruebas sobre el activo y ensayos de carga |
| tests | Pruebas automáticas con pytest, sin hardware |
| modelos | Versiones del modelo con sus parámetros, calibración y validación |
| docs | Documentos del método de la guía, sus generadores (docs/fuentes), evidencias y figuras |
| data/ensayos | Datos de los ensayos usados para calibrar y validar |

## Documentos

En docs, generados con los scripts de docs/fuentes. Concepto de operación (CONOPS), especificación de requisitos (SRS), documento de diseño (SDD), especificación de interfaces (ICD), maqueta digital (con docs/maqueta/maqueta_PC1.json y el modelo 3D maqueta_PC1.glb), modelo MOD-001, operación y sostenimiento, verificación y la presentación de la exposición (7 diapositivas, 7 minutos con la demostración incluida).

## Puesta en marcha

Requisitos previos, Windows 11 con Docker Desktop (WSL2) y Python 3.12. Con el activo real hacen falta además LibreHardwareMonitor 0.9.6 en tools y el controlador PawnIO 2.2.0.

Sin los sensores del portátil, con el activo virtual.

```powershell
powershell -ExecutionPolicy Bypass -File src\infra\instalar.ps1 -Perfil sim
.venv\Scripts\python.exe src\verificacion\prueba_instalacion.py
```

Con el activo real (como administrador).

```powershell
powershell -ExecutionPolicy Bypass -File src\infra\instalar.ps1
powershell -ExecutionPolicy Bypass -File src\infra\gemelo.ps1 arrancar
```

El cuadro de mando queda en http://127.0.0.1:8550. Las credenciales se generan en cada instalación en config/.env, que no se sube al repositorio.

## Pruebas automáticas

```powershell
.venv\Scripts\python.exe src\verificacion\ejecutar_pruebas.py
```

158 pruebas en unos 30 s, sin hardware, sin bus y sin Docker. Ninguna puede escribir el límite real del procesador.
