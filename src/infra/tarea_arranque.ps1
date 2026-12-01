# Registra (o elimina) la tarea programada que arranca el gemelo entero al iniciar sesión. No necesita administrador.
#   powershell -ExecutionPolicy Bypass -File src\infra\tarea_arranque.ps1            registra la tarea
#   powershell -ExecutionPolicy Bypass -File src\infra\tarea_arranque.ps1 -Quitar    la elimina
# Tras el reinicio del 24/11 Docker Desktop no arrancó por sí solo aunque está en la clave Run, así que sin bus no había
# modelo ni control. La tarea ejecuta gemelo.ps1 arrancar 60 s después de iniciar sesión, que arranca Docker Desktop si
# hace falta y espera a que responda, levanta los contenedores, lanza la tarea del conector y el cuadro de mando. Todo
# es idempotente, si algo ya está en marcha no se toca. La salida queda en data\logs\arranque_gemelo.txt.
# El vigilante no depende de esta tarea, arranca con el sistema como SYSTEM y deja el límite al 100 %.
param([switch]$Quitar)

$nombre = 'GemeloTermico-Arranque'
$raiz = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

if ($Quitar) {
    Unregister-ScheduledTask -TaskName $nombre -Confirm:$false -ErrorAction SilentlyContinue
    "Tarea $nombre eliminada"
    return
}
$gemelo = Join-Path $raiz 'src\infra\gemelo.ps1'
$registro = Join-Path $raiz 'data\logs\arranque_gemelo.txt'
New-Item -ItemType Directory -Force (Split-Path $registro) | Out-Null
# Sin comillas dobles dentro de la orden, la línea de comandos de la tarea las quita
$orden = "& { ('== ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' arranque al iniciar sesión'); & '$gemelo' arrancar } *>&1 | Out-File -FilePath '$registro' -Encoding utf8"
$accion = New-ScheduledTaskAction -Execute 'powershell.exe' -WorkingDirectory $raiz `
    -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -Command `"$orden`""
$usuario = "$env:USERDOMAIN\$env:USERNAME"
$disparo = New-ScheduledTaskTrigger -AtLogOn -User $usuario
$disparo.Delay = 'PT60S'                                   # deja que Docker Desktop intente arrancar por su cuenta
$principal = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited
$ajustes = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $nombre -Description 'Gemelo digital térmico, arranque completo al iniciar sesión (gemelo.ps1 arrancar)' `
    -Action $accion -Trigger $disparo -Principal $principal -Settings $ajustes -Force | Out-Null
$t = Get-ScheduledTask -TaskName $nombre
"Tarea $nombre registrada, estado $($t.State), usuario $usuario, nivel $($t.Principal.RunLevel), retraso $($disparo.Delay)"
