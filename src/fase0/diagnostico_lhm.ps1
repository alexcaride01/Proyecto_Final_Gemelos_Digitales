# Fase 0 - Diagnostico 3 con LibreHardwareMonitorLib (SOLO LECTURA). Ejecutar como administrador.
# Carga la libreria sin abrir la interfaz grafica, lista todos los sensores y muestrea 30 s.
# Resultado en docs\fase0_diagnostico_lhm.txt

$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$lhm  = Join-Path $root 'tools\LibreHardwareMonitor-0.9.6\LibreHardwareMonitorLib.dll'
$out  = Join-Path $root 'docs\fase0_diagnostico_lhm.txt'

& {
    "Fecha UTC: $((Get-Date).ToUniversalTime().ToString('o'))"
    "Administrador: $(([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator))"
    "BatteryStatus (2 = enchufado): $((Get-CimInstance Win32_Battery).BatteryStatus)"

    [void][Reflection.Assembly]::LoadFrom($lhm)
    $pc = New-Object LibreHardwareMonitor.Hardware.Computer
    $pc.IsCpuEnabled = $true; $pc.IsGpuEnabled = $true; $pc.IsMotherboardEnabled = $true
    $pc.IsControllerEnabled = $true; $pc.IsBatteryEnabled = $true; $pc.IsMemoryEnabled = $true
    $pc.Open()

    function Walk($hw) { $hw.Update(); $hw; foreach ($s in $hw.SubHardware) { Walk $s } }
    $all = foreach ($h in $pc.Hardware) { Walk $h }

    "`n===== Sensores"
    foreach ($h in $all) {
        "--- [$($h.HardwareType)] $($h.Name)"
        foreach ($s in $h.Sensors) {
            $ctl = if ($s.Control) { "  CONTROL(min=$($s.Control.MinSoftwareValue) max=$($s.Control.MaxSoftwareValue) modo=$($s.Control.ControlMode))" } else { '' }
            "    {0,-12} {1,-34} {2,10}{3}" -f $s.SensorType, $s.Name, $(if ($null -ne $s.Value) { [math]::Round($s.Value,2) } else { 'null' }), $ctl
        }
    }

    $cpu  = $all | Where-Object { $_.HardwareType -eq 'Cpu' } | Select-Object -First 1
    $pick = { param($type, $pat) $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq $type -and $_.Name -match $pat } | Select-Object -First 1 }
    $tPkg = & $pick 'Temperature' 'Package'
    $tMax = & $pick 'Temperature' 'Max'
    $pPkg = & $pick 'Power' 'Package'
    $load = & $pick 'Load' 'Total'
    $fans = $all | ForEach-Object { $_.Sensors } | Where-Object { "$($_.SensorType)" -eq 'Fan' }

    "`n===== Muestreo 30 s (la carga de prueba se lanza desde fuera hacia el segundo 8)"
    for ($i = 0; $i -lt 30; $i++) {
        $cpu.Update(); foreach ($s in $cpu.SubHardware) { $s.Update() }
        foreach ($h in $all | Where-Object { $_.HardwareType -ne 'Cpu' }) { $h.Update() }
        "{0}  Tpkg={1}  Tmax={2}  Ppkg={3} W  carga={4}%  fans={5}" -f (Get-Date).ToString('HH:mm:ss'),
            $tPkg.Value, $tMax.Value, $(if ($pPkg) { [math]::Round($pPkg.Value,1) }), $(if ($load) { [math]::Round($load.Value,0) }),
            (($fans | ForEach-Object { $_.Value }) -join ',')
        Start-Sleep -Seconds 1
    }
    $pc.Close()
} *>&1 | Tee-Object -FilePath $out
