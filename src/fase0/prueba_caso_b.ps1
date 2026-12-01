# Fase 0 - Prueba del caso B. Ejecutar como administrador.
# Cambia el modo de energia de Windows (Equilibrado, Maxima eficiencia, Maximo rendimiento),
# aplica la misma carga de CPU en cada modo y registra temperatura, potencia, frecuencia y RPM.
# Seguridad
#   - La carga se corta si la temperatura de paquete supera 95 grados C (TjMax = 100).
#   - Al terminar, o si algo falla, el modo vuelve SIEMPRE al que habia al empezar (bloque finally).
# Resultado en docs\fase0_prueba_caso_b.txt y docs\fase0_prueba_caso_b.csv

param([int]$Reposo = 30, [int]$Carga = 90, [int]$Hilos = 16, [double]$TCorte = 95)

$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$out  = Join-Path $root 'docs\fase0_prueba_caso_b.txt'
$csv  = Join-Path $root 'docs\fase0_prueba_caso_b.csv'

Add-Type -Namespace Win32 -Name Power -MemberDefinition @'
[DllImport("powrprof.dll")] public static extern uint PowerGetEffectiveOverlayScheme(out Guid g);
[DllImport("powrprof.dll")] public static extern uint PowerSetActiveOverlayScheme(Guid g);
'@
$modos = [ordered]@{
    'Equilibrado'        = [Guid]'00000000-0000-0000-0000-000000000000'
    'Maxima eficiencia'  = [Guid]'961cc777-2547-4f9d-8174-7d86181b8a7a'
    'Maximo rendimiento' = [Guid]'ded574b5-45a0-4f42-8737-46345c09c238'
}
function Get-Overlay { $g = [Guid]::Empty; [void][Win32.Power]::PowerGetEffectiveOverlayScheme([ref]$g); $g }

# Generador de carga con hilos dentro del mismo proceso (arranca al instante y se para con Stop)
Add-Type -TypeDefinition @'
using System; using System.Threading; using System.Runtime.InteropServices;
public static class Burn {
    static volatile bool run;
    // Excluye este proceso de EcoQoS (Windows confina a los E-cores los procesos en segundo plano
    // en modo eficiencia, lo que dejaba la carga en un 25-30 %). Solo afecta a este proceso.
    [StructLayout(LayoutKind.Sequential)] struct PPT { public uint Version; public uint ControlMask; public uint StateMask; }
    [DllImport("kernel32.dll")] static extern bool SetProcessInformation(IntPtr h, int cls, ref PPT info, int size);
    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
    public static bool NoEcoQoS() { var p = new PPT { Version = 1, ControlMask = 1, StateMask = 0 }; return SetProcessInformation(GetCurrentProcess(), 4, ref p, Marshal.SizeOf(p)); }
    public static void Start(int n) { NoEcoQoS(); run = true; for (int i = 0; i < n; i++) { var t = new Thread(() => { double x = 1.0001; while (run) { x = Math.Sqrt(x * 1.0001 + 1.0); } }); t.IsBackground = true; t.Start(); } }
    public static void Stop() { run = false; }
}
'@
$SPS = Add-Type -PassThru -Namespace Win32 -Name Sps -MemberDefinition @'
[StructLayout(LayoutKind.Sequential)] public struct S { public byte AC; public byte Bat; public byte Pct; public byte Saver; public int Life; public int Full; }
[DllImport("kernel32.dll")] public static extern bool GetSystemPowerStatus(out S s);
'@
function Get-AC { $s = New-Object Win32.Sps+S; [void][Win32.Sps]::GetSystemPowerStatus([ref]$s); "AC=$($s.AC) ahorro=$($s.Saver)" }

[void][Reflection.Assembly]::LoadFrom((Join-Path $root 'tools\LibreHardwareMonitor-0.9.6\LibreHardwareMonitorLib.dll'))
$pc = New-Object LibreHardwareMonitor.Hardware.Computer; $pc.IsCpuEnabled = $true; $pc.Open()
$cpu  = $pc.Hardware | Where-Object { "$($_.HardwareType)" -eq 'Cpu' } | Select-Object -First 1
$cpu.Update()
$sT   = $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq 'Temperature' -and $_.Name -eq 'CPU Package' }
$sP   = $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq 'Power' -and $_.Name -eq 'CPU Package' }
$sL   = $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq 'Load' -and $_.Name -eq 'CPU Total' }
$sF   = $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq 'Clock' -and $_.Name -match 'P-Core' }
$om   = Get-CimInstance -Namespace root/wmi -ClassName LENOVO_OTHER_METHOD | Select-Object -First 1
function Get-Rpm { try { (Invoke-CimMethod -InputObject $om -MethodName GetFeatureValue -Arguments @{ IDs = [uint32]0x04030001 }).value } catch { $null } }

$inicial = Get-Overlay
$filas = New-Object System.Collections.Generic.List[object]
$jobs = @()

& {
    "Fecha UTC: $((Get-Date).ToUniversalTime().ToString('o'))"
    "Alimentacion: $(Get-AC)  (AC=1 enchufado)"
    "Modo inicial: $inicial"
    $cargando = $false
    try {
        foreach ($nombre in $modos.Keys) {
            $r = [Win32.Power]::PowerSetActiveOverlayScheme($modos[$nombre])
            "`n===== $nombre  (set=$r, efectivo=$(Get-Overlay))"
            $t0 = Get-Date
            while (((Get-Date) - $t0).TotalSeconds -lt ($Reposo + $Carga)) {
                $seg = [int]((Get-Date) - $t0).TotalSeconds
                $fase = if ($seg -lt $Reposo) { 'reposo' } else { 'carga' }
                if ($fase -eq 'carga' -and -not $cargando) { [Burn]::Start($Hilos); $cargando = $true }
                $cpu.Update()
                $T = $sT.Value; $P = $sP.Value
                $F = ($sF | ForEach-Object { $_.Value } | Measure-Object -Average).Average
                $fila = [pscustomobject]@{ hora = (Get-Date).ToString('HH:mm:ss'); modo = $nombre; fase = $fase; seg = $seg
                    T_pkg = $T; P_pkg = [math]::Round($P,1); carga = [math]::Round($sL.Value,0); f_pcore = [math]::Round($F,0); rpm = Get-Rpm }
                $filas.Add($fila)
                "{0} {1,-6} s={2,3}  T={3,3}  P={4,5} W  carga={5,3}%  fP={6,5} MHz  rpm={7}" -f $fila.hora, $fase, $seg, $T, $fila.P_pkg, $fila.carga, $fila.f_pcore, $fila.rpm
                if ($T -ge $TCorte) { "CORTE DE SEGURIDAD T=$T"; [Burn]::Stop(); $cargando = $false; break }
                Start-Sleep -Milliseconds 900
            }
            [Burn]::Stop(); $cargando = $false
        }
    }
    finally {
        [Burn]::Stop()
        [void][Win32.Power]::PowerSetActiveOverlayScheme($inicial)
        "`nModo restaurado: $(Get-Overlay)  (inicial $inicial)"
        $pc.Close()
    }

    "`n===== Resumen (ultimos 20 s de carga de cada modo)"
    foreach ($nombre in $modos.Keys) {
        $c = $filas | Where-Object { $_.modo -eq $nombre -and $_.fase -eq 'carga' } | Select-Object -Last 20
        $re = $filas | Where-Object { $_.modo -eq $nombre -and $_.fase -eq 'reposo' } | Select-Object -Last 5
        "{0,-20} reposo T={1,5:N1} rpm={2,5:N0}  |  carga T={3,5:N1} Tmax={4,3} P={5,5:N1} W fP={6,5:N0} MHz rpm={7,5:N0} rpmMax={8}" -f $nombre,
            ($re.T_pkg | Measure-Object -Average).Average, ($re.rpm | Measure-Object -Average).Average,
            ($c.T_pkg | Measure-Object -Average).Average, ($c.T_pkg | Measure-Object -Maximum).Maximum,
            ($c.P_pkg | Measure-Object -Average).Average, ($c.f_pcore | Measure-Object -Average).Average,
            ($c.rpm | Measure-Object -Average).Average, ($c.rpm | Measure-Object -Maximum).Maximum
    }
} *>&1 | Tee-Object -FilePath $out

$filas | Export-Csv -Path $csv -NoTypeInformation -Encoding UTF8
