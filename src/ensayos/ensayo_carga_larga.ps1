# Ensayo de carga larga (cierre de TBD-01 y riesgo R-01). Ejecutar como administrador y con el cargador conectado.
# Fases  reposo $Reposo s, carga del 100 % durante $Carga s y enfriamiento $Enfriamiento s.
# No modifica el limite del procesador (se queda en el valor de fabrica). Solo genera carga y registra.
# Seguridad  la carga se corta si la temperatura del paquete llega a $TCorte grados C.
# Resultado en data\ensayos\carga_larga_<fecha>.csv y .txt

param([int]$Reposo = 60, [int]$Carga = 600, [int]$Enfriamiento = 300, [int]$Hilos = 16, [double]$TCorte = 95, [switch]$PermitirBateria)

$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$dir  = Join-Path $root 'data\ensayos'
New-Item -ItemType Directory -Force $dir | Out-Null
$sello = (Get-Date).ToString('yyyyMMdd_HHmm')
$csv  = Join-Path $dir "carga_larga_$sello.csv"
$log  = Join-Path $dir "carga_larga_$sello.txt"

Add-Type -TypeDefinition @'
using System; using System.Threading; using System.Runtime.InteropServices;
public static class Burn {
    static volatile bool run;
    [StructLayout(LayoutKind.Sequential)] struct PPT { public uint Version; public uint ControlMask; public uint StateMask; }
    [DllImport("kernel32.dll")] static extern bool SetProcessInformation(IntPtr h, int cls, ref PPT info, int size);
    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
    public static bool NoEcoQoS() { var p = new PPT { Version = 1, ControlMask = 1, StateMask = 0 }; return SetProcessInformation(GetCurrentProcess(), 4, ref p, Marshal.SizeOf(p)); }
    public static void Start(int n) { run = true; for (int i = 0; i < n; i++) { var t = new Thread(() => { double x = 1.0001; while (run) { x = Math.Sqrt(x * 1.0001 + 1.0); } }); t.IsBackground = true; t.Start(); } }
    public static void Stop() { run = false; }
}
public static class Pw {
    [StructLayout(LayoutKind.Sequential)] public struct S { public byte AC; public byte Bat; public byte Pct; public byte Saver; public int Life; public int Full; }
    [DllImport("kernel32.dll")] public static extern bool GetSystemPowerStatus(out S s);
    [DllImport("powrprof.dll")] public static extern uint PowerGetEffectiveOverlayScheme(out Guid g);
}
'@
function Get-AC { $s = New-Object Pw+S; [void][Pw]::GetSystemPowerStatus([ref]$s); [int]$s.AC }
function Get-Modo { $g = [Guid]::Empty; [void][Pw]::PowerGetEffectiveOverlayScheme([ref]$g); switch ("$g") { '961cc777-2547-4f9d-8174-7d86181b8a7a' { 'eficiencia' } '00000000-0000-0000-0000-000000000000' { 'equilibrado' } 'ded574b5-45a0-4f42-8737-46345c09c238' { 'rendimiento' } default { "$g" } } }

[void][Reflection.Assembly]::LoadFrom((Join-Path $root 'tools\LibreHardwareMonitor-0.9.6\LibreHardwareMonitorLib.dll'))
$pc = New-Object LibreHardwareMonitor.Hardware.Computer
$pc.IsCpuEnabled = $true; $pc.IsStorageEnabled = $true; $pc.IsMemoryEnabled = $true; $pc.IsBatteryEnabled = $true
$pc.Open()
function Walk($hw) { $hw.Update(); $hw; foreach ($s in $hw.SubHardware) { Walk $s } }
$hwall = foreach ($h in $pc.Hardware) { Walk $h }
$cpu = $hwall | Where-Object { "$($_.HardwareType)" -eq 'Cpu' } | Select-Object -First 1
$ssd = $hwall | Where-Object { "$($_.HardwareType)" -eq 'Storage' } | Select-Object -First 1
$ram = $hwall | Where-Object { "$($_.HardwareType)" -eq 'Memory' -and $_.Name -match 'Micron' } | Select-Object -First 1
function S($hw, $tipo, $patron) { if ($hw) { $hw.Sensors | Where-Object { "$($_.SensorType)" -eq $tipo -and $_.Name -match $patron } | Select-Object -First 1 } }
$sT = S $cpu 'Temperature' '^CPU Package$'; $sTmax = S $cpu 'Temperature' '^Core Max$'
$sDist = $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq 'Temperature' -and $_.Name -match 'Distance to TjMax' }
$sP = S $cpu 'Power' '^CPU Package$'; $sPc = S $cpu 'Power' '^CPU Cores$'; $sL = S $cpu 'Load' '^CPU Total$'
$sFp = $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq 'Clock' -and $_.Name -match '^P-Core' }
$sFe = $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq 'Clock' -and $_.Name -match '^E-Core' }
$sSsd = S $ssd 'Temperature' 'Composite'; $sRam = S $ram 'Temperature' 'DIMM'
$om = Get-CimInstance -Namespace root/wmi -ClassName LENOVO_OTHER_METHOD | Select-Object -First 1
function Get-Rpm { try { (Invoke-CimMethod -InputObject $om -MethodName GetFeatureValue -Arguments @{ IDs = [uint32]0x04030001 }).value } catch { $null } }
$lim = (powercfg /q SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX | Select-String '0x' | Select-Object -Last 2 | ForEach-Object { [Convert]::ToInt32(($_.Line -split '0x')[1].Trim(), 16) }) -join '/'

& {
    "Inicio UTC: $((Get-Date).ToUniversalTime().ToString('o'))"
    "Alimentacion AC=$(Get-AC)  modo=$(Get-Modo)  limite AC/DC=$lim  EcoQoS excluido=$([Burn]::NoEcoQoS())"
    if ((Get-AC) -ne 1 -and -not $PermitirBateria) { "ABORTADO, el equipo no esta conectado al cargador"; return }
    $t0 = Get-Date
    $total = $Reposo + $Carga + $Enfriamiento
    $cargando = $false; $corte = $false
    $filas = New-Object System.Collections.Generic.List[object]
    try {
        while ($true) {
            $tic = Get-Date
            $s = ((Get-Date) - $t0).TotalSeconds
            if ($s -ge $total) { break }
            $fase = if ($s -lt $Reposo) { 'reposo' } elseif ($s -lt $Reposo + $Carga -and -not $corte) { 'carga' } else { 'enfriamiento' }
            if ($fase -eq 'carga' -and -not $cargando) { [Burn]::Start($Hilos); $cargando = $true }
            if ($fase -ne 'carga' -and $cargando) { [Burn]::Stop(); $cargando = $false }
            $cpu.Update(); if ($ssd) { $ssd.Update() }; if ($ram) { $ram.Update() }
            $T = $sT.Value
            $fila = [pscustomobject]@{
                ts_utc = (Get-Date).ToUniversalTime().ToString('o'); seg = [math]::Round($s, 1); fase = $fase
                T_pkg = $T; T_max = $sTmax.Value; dist_tjmax_min = ($sDist | ForEach-Object { $_.Value } | Measure-Object -Minimum).Minimum
                P_pkg = [math]::Round($sP.Value, 2); P_cores = [math]::Round($sPc.Value, 2); carga = [math]::Round($sL.Value, 1)
                f_pcore = [math]::Round(($sFp | ForEach-Object { $_.Value } | Measure-Object -Average).Average, 0)
                f_ecore = [math]::Round(($sFe | ForEach-Object { $_.Value } | Measure-Object -Average).Average, 0)
                rpm = Get-Rpm; T_ssd = $sSsd.Value; T_ram = $sRam.Value; modo = Get-Modo; ac = Get-AC }
            $filas.Add($fila)
            if ([int]$s % 15 -eq 0) { "{0,6:N0} s {1,-12} T={2,3} Tmax={3,3} dist={4,3} P={5,5} W f={6,5} MHz rpm={7} SSD={8} RAM={9} AC={10}" -f $s, $fase, $T, $fila.T_max, $fila.dist_tjmax_min, $fila.P_pkg, $fila.f_pcore, $fila.rpm, $fila.T_ssd, $fila.T_ram, $fila.ac }
            if ($T -ge $TCorte -and -not $corte) { "CORTE DE SEGURIDAD a los $([math]::Round($s)) s con T=$T"; [Burn]::Stop(); $cargando = $false; $corte = $true }
            $resto = 1000 - ((Get-Date) - $tic).TotalMilliseconds   # periodo de muestreo de 1 s
            if ($resto -gt 0) { Start-Sleep -Milliseconds ([int]$resto) }
        }
    }
    finally {
        [Burn]::Stop()
        $pc.Close()
        $filas | Export-Csv -Path $csv -NoTypeInformation -Encoding UTF8
        $c = $filas | Where-Object { $_.fase -eq 'carga' }
        "`nResumen de la fase de carga ($($c.Count) muestras)"
        "Tmax paquete {0}  Tmax nucleo {1}  distancia minima a TjMax {2}" -f ($c.T_pkg | Measure-Object -Maximum).Maximum, ($c.T_max | Measure-Object -Maximum).Maximum, ($c.dist_tjmax_min | Measure-Object -Minimum).Minimum
        "Potencia media {0:N1} W  ultimos 60 s {1:N1} W  frecuencia P media {2:N0} MHz  RPM max {3}" -f ($c.P_pkg | Measure-Object -Average).Average, (($c | Select-Object -Last 60).P_pkg | Measure-Object -Average).Average, ($c.f_pcore | Measure-Object -Average).Average, ($c.rpm | Measure-Object -Maximum).Maximum
        "Fin UTC: $((Get-Date).ToUniversalTime().ToString('o'))  CSV $csv"
    }
} *>&1 | Tee-Object -FilePath $log
