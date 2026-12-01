# Registra (o elimina) la tarea programada del conector del gemelo digital (UD-01). Ejecutar como administrador.
#   powershell -ExecutionPolicy Bypass -File src\infra\tarea_conector.ps1            registra y arranca
#   powershell -ExecutionPolicy Bypass -File src\infra\tarea_conector.ps1 -Quitar    detiene y elimina
# La tarea arranca al iniciar sesión el usuario actual, con privilegios máximos, sin ventana, se reinicia si falla
# y no se detiene con batería. En la Fase 1 el conector solo lee, no modifica nada del equipo.
param([switch]$Quitar)

$nombre = 'GemeloTermico-Conector'
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$salida = Join-Path $raiz 'data\logs\tarea_conector.txt'
New-Item -ItemType Directory -Force (Split-Path $salida) | Out-Null

& {
    if ($Quitar) {
        Stop-ScheduledTask -TaskName $nombre -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $nombre -Confirm:$false -ErrorAction SilentlyContinue
        "Tarea $nombre eliminada"
        return
    }
    $pyw = Join-Path $raiz '.venv\Scripts\pythonw.exe'
    $script = Join-Path $raiz 'src\captura\conector.py'
    if (-not (Test-Path $pyw)) { "No existe $pyw"; return }
    $usuario = "$env:USERDOMAIN\$env:USERNAME"
    $accion = New-ScheduledTaskAction -Execute $pyw -Argument "`"$script`"" -WorkingDirectory $raiz
    $disparo = New-ScheduledTaskTrigger -AtLogOn -User $usuario
    $disparo.Delay = 'PT30S'                                   # deja arrancar antes el escritorio y Docker
    $principal = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Highest
    $ajustes = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $nombre -Description 'Gemelo digital térmico, conector UD-01 (lectura de sensores y publicación en el bus local)' `
        -Action $accion -Trigger $disparo -Principal $principal -Settings $ajustes -Force | Out-Null
    Start-ScheduledTask -TaskName $nombre
    Start-Sleep -Seconds 3
    $t = Get-ScheduledTask -TaskName $nombre
    "Tarea $nombre registrada, estado $($t.State), usuario $usuario, nivel $($t.Principal.RunLevel)"
} *>&1 | Out-File -FilePath $salida -Encoding utf8
