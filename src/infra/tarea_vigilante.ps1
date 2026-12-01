# Registra (o elimina) la tarea programada del vigilante del gemelo digital (UD-02). Ejecutar como administrador.
#   powershell -ExecutionPolicy Bypass -File src\infra\tarea_vigilante.ps1            registra y arranca
#   powershell -ExecutionPolicy Bypass -File src\infra\tarea_vigilante.ps1 -Quitar    detiene, elimina y deja el 100 %
# La tarea arranca al iniciar el sistema con la cuenta SYSTEM (decisión D-07 del SDD), sin ventana, y no se detiene con
# batería. El vigilante solo puede escribir el valor de fábrica del 100 % del límite.
# Además se lanza cada minuto con IgnoreNew. Mientras el vigilante vive no arranca nada, y si termina (orden de
# reinicio o fallo) vuelve en menos de un minuto. La opción de reiniciar si falla no basta, porque el Programador de
# tareas solo la aplica cuando la tarea no llega a arrancar, no cuando el programa sale con error (24/11).
param([switch]$Quitar)

$nombre = 'GemeloTermico-Vigilante'
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$salida = Join-Path $raiz 'data\logs\tarea_vigilante.txt'
New-Item -ItemType Directory -Force (Split-Path $salida) | Out-Null

& {
    if ($Quitar) {
        Stop-ScheduledTask -TaskName $nombre -ErrorAction SilentlyContinue
        Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match 'vigilante\.py' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Unregister-ScheduledTask -TaskName $nombre -Confirm:$false -ErrorAction SilentlyContinue
        foreach ($alias in 'PROCTHROTTLEMAX', 'PROCTHROTTLEMAX1', 'PROCTHROTTLEMAX2') {   # las tres clases de núcleo
            powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR $alias 100
            powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR $alias 100
        }
        powercfg /setactive SCHEME_CURRENT
        "Tarea $nombre eliminada y límite al 100 %"
        return
    }
    $pyw = Join-Path $raiz '.venv\Scripts\pythonw.exe'
    $script = Join-Path $raiz 'src\control\vigilante.py'
    if (-not (Test-Path $pyw)) { "No existe $pyw"; return }
    $accion = New-ScheduledTaskAction -Execute $pyw -Argument "`"$script`"" -WorkingDirectory $raiz
    $disparo = @((New-ScheduledTaskTrigger -AtStartup),
                 (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)))
    $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    $ajustes = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $nombre -Description 'Gemelo digital térmico, vigilante UD-02 (devuelve el límite del procesador al 100 % si el gemelo falla)' `
        -Action $accion -Trigger $disparo -Principal $principal -Settings $ajustes -Force | Out-Null
    Start-ScheduledTask -TaskName $nombre
    Start-Sleep -Seconds 5
    $t = Get-ScheduledTask -TaskName $nombre
    "Tarea $nombre registrada, estado $($t.State), cuenta $($t.Principal.UserId)"
} *>&1 | Out-File -FilePath $salida -Encoding utf8
