# Arranque, parada y estado del gemelo digital térmico (procedimiento de operación, paso 8 de la guía).
#   powershell -ExecutionPolicy Bypass -File src\infra\gemelo.ps1 arrancar    plataforma, servicios, conector y cuadro de mando
#   powershell -ExecutionPolicy Bypass -File src\infra\gemelo.ps1 parar       parada ordenada con el límite al 100 %
#   powershell -ExecutionPolicy Bypass -File src\infra\gemelo.ps1 estado      servicios, latidos y límite actual
# No necesita administrador. El vigilante (tarea de SYSTEM) no se toca, sigue garantizando la vuelta a fábrica.
# Orden de parada. Primero el cuadro de mando y el control (al recibir SIGTERM deja el límite al 100 %), después el
# conector, que también deja el 100 % al salir y necesita el bus para recibir la orden, y por último la plataforma.
param([Parameter(Position = 0)][ValidateSet('arrancar', 'parar', 'estado')][string]$Accion = 'estado')

$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $raiz
$py = Join-Path $raiz '.venv\Scripts\python.exe'
$pyw = Join-Path $raiz '.venv\Scripts\pythonw.exe'
$compose = @('compose', '--env-file', 'config/.env')

function Get-Servidor { Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match 'dashboard\\servidor\.py' } }

function Show-Estado {
    "== contenedores"
    docker @compose ps --format '{{.Service}}  {{.Status}}' 2>$null
    "== activo y latidos"
    & $py src\infra\modo_sim.py estado 2>$null
    "== límite del procesador (mínimo de las tres clases de núcleo, con cargador y con batería)"
    & $py -c "import sys; sys.path.insert(0, r'src\comun'); import potencia; print(potencia.leer_limite())"
    "== cuadro de mando"
    if (Get-Servidor) { "en marcha en http://127.0.0.1:8550" } else { "parado" }
}

switch ($Accion) {
    'arrancar' {
        # Si Docker Desktop está cerrado (por ejemplo tras un reinicio cancelado a medias, 24/11) se arranca y se espera
        docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) {
            "Arrancando Docker Desktop..."
            docker desktop start 2>&1 | Out-Null
            $t0 = Get-Date
            do { Start-Sleep -Seconds 3; docker info --format '{{.ServerVersion}}' 2>$null | Out-Null }
            while ($LASTEXITCODE -ne 0 -and ((Get-Date) - $t0).TotalSeconds -lt 180)
            if ($LASTEXITCODE -ne 0) { "Docker Desktop no responde tras 3 minutos, se cancela el arranque"; exit 1 }
        }
        "Arrancando la plataforma y los servicios..."
        docker @compose up -d 2>&1 | Select-String 'Started|Running|Created|Error'
        "Lanzando el conector (tarea GemeloTermico-Conector)..."
        try { Start-ScheduledTask -TaskName 'GemeloTermico-Conector' -ErrorAction Stop } catch { "No se pudo lanzar la tarea del conector, $($_.Exception.Message)" }
        # El vigilante es una tarea de SYSTEM, sin administrador solo se puede comprobar por su latido (ver el estado al final)
        if (-not (Get-Servidor)) {
            "Arrancando el cuadro de mando en http://127.0.0.1:8550 ..."
            Start-Process -FilePath $pyw -ArgumentList 'src\dashboard\servidor.py' -WorkingDirectory $raiz -WindowStyle Hidden
        }
        Start-Sleep -Seconds 8
        Show-Estado
    }
    'parar' {
        "Parando el cuadro de mando..."
        Get-Servidor | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
        "Parando el control (deja el límite al 100 %)..."
        docker @compose stop control 2>&1 | Select-String 'Stopped|Error'
        "Parando el conector (necesita el bus, por eso va antes que la plataforma)..."
        & $py -c "import sys, time; sys.path.insert(0, r'src\comun'); import gdbus; b = gdbus.Servicio('parada-gemelo', 'IHM', {}); b.arrancar(); time.sleep(2); b.publicar('gd/pc1/sistema/parada/conector', {'motivo': 'parada del gemelo'}); time.sleep(1); b.cerrar()" 2>$null
        Start-Sleep -Seconds 4
        "Parando el resto de servicios y la plataforma..."
        docker @compose --profile sim stop 2>&1 | Select-String 'Stopped|Error'
        "Límite tras la parada"
        & $py -c "import sys; sys.path.insert(0, r'src\comun'); import potencia; print(potencia.leer_limite())"
    }
    'estado' { Show-Estado }
}
