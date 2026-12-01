# Instalación reproducible del gemelo digital térmico en otra máquina (REQ-0121, paso 8 de la guía).
#   powershell -ExecutionPolicy Bypass -File src\infra\instalar.ps1 -Comprobar   solo revisa los requisitos, no cambia nada
#   powershell -ExecutionPolicy Bypass -File src\infra\instalar.ps1              instala (como administrador)
# Requisitos previos que no instala este script (se indican si faltan)
#   Windows 11 con WSL2 y Docker Desktop en marcha, Python 3.12 (lanzador py), LibreHardwareMonitor 0.9.6 descomprimido
#   en tools\LibreHardwareMonitor-0.9.6 y el controlador PawnIO 2.2.0 instalado (firmado, compatible con la integridad
#   de memoria). Node.js solo hace falta para volver a compilar la interfaz (tools\node, la carpeta dist ya va incluida).
# Pasos. Entorno virtual y dependencias, credenciales aleatorias (no se imprimen), usuarios y ACL del bus, PIN del
# administrador, imágenes y contenedores, tareas programadas del conector y del vigilante y arranque del gemelo.
# Perfil sim (otra máquina sin los sensores de PC1, paquete de src\infra\empaquetar.py)
#   powershell -ExecutionPolicy Bypass -File src\infra\instalar.ps1 -Perfil sim [-Comprobar] [-Proyecto nombre]
#   Sin administrador, LibreHardwareMonitor, PawnIO ni tareas programadas. Levanta la plataforma con el activo virtual
#   y el cuadro de mando. -Proyecto da otro nombre al proyecto de Docker, a su red y a su imagen, para una segunda
#   instalación limpia en un equipo que ya tiene el gemelo (con la del gemelo real parada, por los puertos).
param([switch]$Comprobar, [ValidateSet('real', 'sim')][string]$Perfil = 'real', [string]$Proyecto = '')

$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $raiz
$fallos = 0
function Test-Requisito($nombre, $ok, $ayuda) {
    if ($ok) { "  OK     $nombre" } else { "  FALTA  $nombre. $ayuda"; $script:fallos++ }
}

"Comprobación de requisitos, perfil $Perfil"
$sim = $Perfil -eq 'sim'
function Test-Real($nombre, $ok, $ayuda) {
    if ($sim) { "  --     $nombre, no hace falta con el perfil sim" } else { Test-Requisito $nombre $ok $ayuda }
}
$os = Get-CimInstance Win32_OperatingSystem
Test-Requisito "Windows 10 u 11 de 64 bits ($($os.Caption))" ($os.OSArchitecture -match '64') 'El gemelo solo funciona en Windows de 64 bits'
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Test-Real 'Permisos de administrador' ($admin -or $Comprobar) 'Ejecutar PowerShell como administrador para registrar las tareas'
$py = Get-Command py -ErrorAction SilentlyContinue
$pyv = if ($py) { (& py -3.12 --version 2>&1) } else { '' }
Test-Requisito "Python 3.12 ($pyv)" ($pyv -match '3\.12') 'Instalar Python 3.12 desde python.org con el lanzador py'
$dk = Get-Command docker -ErrorAction SilentlyContinue
$dkok = $dk -and ((docker info --format '{{.ServerVersion}}' 2>$null) -ne $null)
Test-Requisito 'Docker Desktop en marcha' $dkok 'Instalar Docker Desktop con WSL2 y arrancarlo'
Test-Requisito 'WSL2' ((wsl --status 2>$null) -ne $null) 'Activar WSL2 (wsl --install)'
Test-Real 'LibreHardwareMonitor 0.9.6 en tools' (Test-Path 'tools\LibreHardwareMonitor-0.9.6\LibreHardwareMonitorLib.dll') 'Descargarlo de su repositorio oficial y descomprimirlo en tools\LibreHardwareMonitor-0.9.6'
$pawn = Get-CimInstance Win32_SystemDriver -Filter "Name like 'PawnIO%'" -ErrorAction SilentlyContinue
Test-Real 'Controlador PawnIO' ($pawn -ne $null) 'Instalar PawnIO 2.2.0 desde su web oficial (necesario para leer temperatura y potencia)'
Test-Requisito 'Interfaz compilada (src\dashboard\web\dist)' (Test-Path 'src\dashboard\web\dist\index.html') 'Compilar con tools\node y npm run build en src\dashboard\web'
Test-Real 'Cargador conectado (recomendado para los ensayos)' ((Get-CimInstance Win32_Battery).BatteryStatus -eq 2) 'Conectar el cargador'
"Configuración actual"
"  config\.env $(if (Test-Path 'config\.env') { 'existe, se conserva' } else { 'no existe, se generará' })"
"  entorno virtual $(if (Test-Path '.venv\Scripts\python.exe') { 'existe' } else { 'se creará' })"

if ($Comprobar) {
    if ($fallos) { "Faltan $fallos requisitos, no se instala nada (modo comprobación)" } else { "Todos los requisitos están, se puede instalar" }
    return
}
if ($fallos) { "Faltan $fallos requisitos, se detiene la instalación"; exit 1 }
$dc = @('compose', '--env-file', 'config/.env')
if ($Proyecto) { $dc += @('-p', $Proyecto) }

"1. Entorno virtual y dependencias"
if (-not (Test-Path '.venv\Scripts\python.exe')) { py -3.12 -m venv .venv }
& .venv\Scripts\python.exe -m pip install --quiet -r requirements.txt
"2. Credenciales, usuarios y ACL del bus, PIN del administrador (no se imprimen)"
& .venv\Scripts\python.exe src\infra\generar_credenciales.py
& .venv\Scripts\python.exe src\infra\crear_passwd_mosquitto.py
& .venv\Scripts\python.exe src\infra\crear_acl_mosquitto.py
& .venv\Scripts\python.exe src\infra\crear_pin_ihm.py
if ($Proyecto -and -not (Select-String -Path 'config\.env' -Pattern '^IMAGEN_SERVICIOS=' -Quiet)) {
    Add-Content -Path 'config\.env' -Encoding utf8 -Value "IMAGEN_SERVICIOS=$Proyecto-servicios", "RED_DOCKER=$Proyecto-red"
}
"3. Imágenes y contenedores"
docker @dc build
docker @dc up -d
if ($sim) {
    "4. Activo virtual y cuadro de mando (perfil sim, sin tareas programadas)"
    docker @dc --profile sim up -d simulador
    Start-Process -FilePath (Resolve-Path '.venv\Scripts\pythonw.exe') -ArgumentList 'src\dashboard\servidor.py' -WorkingDirectory $raiz
    Start-Sleep -Seconds 8
    docker @dc --profile sim ps --format '  {{.Service}} {{.State}}'
    "Instalación terminada. Cuadro de mando en http://127.0.0.1:8550. Comprobación con .venv\Scripts\python.exe src\verificacion\prueba_instalacion.py"
    return
}
"4. Tareas programadas del conector, del vigilante y del arranque al iniciar sesión"
powershell -ExecutionPolicy Bypass -File src\infra\tarea_conector.ps1
powershell -ExecutionPolicy Bypass -File src\infra\tarea_vigilante.ps1
powershell -ExecutionPolicy Bypass -File src\infra\tarea_arranque.ps1
"5. Arranque y comprobación"
powershell -ExecutionPolicy Bypass -File src\infra\gemelo.ps1 arrancar
"Instalación terminada. Cuadro de mando en http://127.0.0.1:8550"
