# Fase 0 - Sensores de temperatura de todas las piezas (SOLO LECTURA). Ejecutar como administrador.
# Activa en LibreHardwareMonitor CPU, GPU, memoria, almacenamiento, placa, controladores, red y bateria
# y lista todos los sensores de temperatura y de potencia. Resultado en docs\fase0_sensores_extra.txt

$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$out  = Join-Path $root 'docs\fase0_sensores_extra.txt'
[void][Reflection.Assembly]::LoadFrom((Join-Path $root 'tools\LibreHardwareMonitor-0.9.6\LibreHardwareMonitorLib.dll'))

& {
    "Fecha UTC: $((Get-Date).ToUniversalTime().ToString('o'))"
    $pc = New-Object LibreHardwareMonitor.Hardware.Computer
    foreach ($p in 'IsCpuEnabled','IsGpuEnabled','IsMemoryEnabled','IsStorageEnabled','IsMotherboardEnabled','IsControllerEnabled','IsNetworkEnabled','IsBatteryEnabled','IsPsuEnabled') { $pc.$p = $true }
    $pc.Open()
    function Walk($hw) { $hw.Update(); $hw; foreach ($s in $hw.SubHardware) { Walk $s } }
    $all = foreach ($h in $pc.Hardware) { Walk $h }
    foreach ($h in $all) {
        $sens = $h.Sensors | Where-Object { "$($_.SensorType)" -in 'Temperature','Power','Fan','Control','Voltage','Current' }
        "--- [$($h.HardwareType)] $($h.Name)  (sensores de interes $($sens.Count) de $($h.Sensors.Count))"
        foreach ($s in $sens) {
            "    {0,-12} {1,-40} {2}" -f $s.SensorType, $s.Name, $(if ($null -ne $s.Value) { [math]::Round($s.Value,2) } else { 'null' })
        }
    }
    $pc.Close()
    "`n--- Zonas termicas ACPI"
    Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue |
        ForEach-Object { "$($_.InstanceName)  $([math]::Round($_.CurrentTemperature/10 - 273.15,1)) C  (critica $([math]::Round($_.CriticalTripPoint/10 - 273.15,1)) C)" }
    "`n--- Fiabilidad del disco (Windows)"
    Get-PhysicalDisk | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue | Select-Object Temperature, TemperatureMax, Wear | Format-List | Out-String
} *>&1 | Tee-Object -FilePath $out
