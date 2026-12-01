# Fase 0 - Prueba del caso C (limite del estado maximo del procesador). Ejecutar como administrador.
# Fases  reposo (100 %), carga con limite 100 %, carga con limite $Limite %, reposo (100 %).
# Seguridad
#   - La carga se corta si la temperatura de paquete llega a 95 grados C (TjMax = 100).
#   - PROCTHROTTLEMAX vuelve SIEMPRE a los valores iniciales de AC y DC (bloque finally).
# Resultado en docs\fase0_prueba_caso_c.txt y docs\fase0_prueba_caso_c.csv

param([int]$Reposo = 20, [int]$Carga = 60, [int]$Limite = 60, [int]$Hilos = 16, [double]$TCorte = 95)

$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$out  = Join-Path $root 'docs\fase0_prueba_caso_c.txt'
$csv  = Join-Path $root 'docs\fase0_prueba_caso_c.csv'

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
'@

function Get-ThrottleMax {
    $txt = powercfg /q SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX | Out-String
    $v = [regex]::Matches($txt, ':\s*0x([0-9a-fA-F]{8})\s*$', 'Multiline') | Select-Object -Last 2 | ForEach-Object { [Convert]::ToInt32($_.Groups[1].Value, 16) }
    [pscustomobject]@{ AC = $v[0]; DC = $v[1] }
}
function Set-ThrottleMax([int]$ac, [int]$dc) {
    powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX $ac | Out-Null
    powercfg /setdcvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX $dc | Out-Null
    powercfg /setactive SCHEME_CURRENT | Out-Null
}

[void][Reflection.Assembly]::LoadFrom((Join-Path $root 'tools\LibreHardwareMonitor-0.9.6\LibreHardwareMonitorLib.dll'))
$pc = New-Object LibreHardwareMonitor.Hardware.Computer; $pc.IsCpuEnabled = $true; $pc.Open()
$cpu = $pc.Hardware | Where-Object { "$($_.HardwareType)" -eq 'Cpu' } | Select-Object -First 1
$cpu.Update()
$sT = $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq 'Temperature' -and $_.Name -eq 'CPU Package' }
$sP = $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq 'Power' -and $_.Name -eq 'CPU Package' }
$sL = $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq 'Load' -and $_.Name -eq 'CPU Total' }
$sF = $cpu.Sensors | Where-Object { "$($_.SensorType)" -eq 'Clock' -and $_.Name -match 'P-Core' }
$om = Get-CimInstance -Namespace root/wmi -ClassName LENOVO_OTHER_METHOD | Select-Object -First 1
function Get-Rpm { try { (Invoke-CimMethod -InputObject $om -MethodName GetFeatureValue -Arguments @{ IDs = [uint32]0x04030001 }).value } catch { $null } }

$ini = Get-ThrottleMax
$filas = New-Object System.Collections.Generic.List[object]
$fases = @(
    @{ n = 'reposo';      lim = 100;     carga = $false; dur = $Reposo },
    @{ n = 'carga_100';   lim = 100;     carga = $true;  dur = $Carga },
    @{ n = "carga_$Limite"; lim = $Limite; carga = $true;  dur = $Carga },
    @{ n = 'reposo_fin';  lim = 100;     carga = $false; dur = $Reposo }
)

& {
    "Fecha UTC: $((Get-Date).ToUniversalTime().ToString('o'))"
    "PROCTHROTTLEMAX inicial  AC=$($ini.AC) %  DC=$($ini.DC) %"
    "Exclusion de EcoQoS para este proceso: $([Burn]::NoEcoQoS())"
    $corte = $false
    try {
        foreach ($f in $fases) {
            if ($corte -and $f.carga) { continue }
            Set-ThrottleMax $f.lim $f.lim
            $act = Get-ThrottleMax
            "`n===== $($f.n)  (limite pedido $($f.lim) %, aplicado AC=$($act.AC) DC=$($act.DC))"
            if ($f.carga) { [Burn]::Start($Hilos) }
            $t0 = Get-Date
            while (((Get-Date) - $t0).TotalSeconds -lt $f.dur) {
                $cpu.Update()
                $T = $sT.Value; $P = $sP.Value
                $frec = ($sF | ForEach-Object { $_.Value } | Measure-Object -Average).Average
                $fila = [pscustomobject]@{ hora = (Get-Date).ToString('HH:mm:ss'); fase = $f.n; limite = $f.lim; seg = [int]((Get-Date) - $t0).TotalSeconds
                    T_pkg = $T; P_pkg = [math]::Round($P,1); carga = [math]::Round($sL.Value,0); f_pcore = [math]::Round($frec,0); rpm = Get-Rpm }
                $filas.Add($fila)
                "{0} {1,-10} s={2,3}  T={3,3}  P={4,5} W  carga={5,3}%  fP={6,5} MHz  rpm={7}" -f $fila.hora, $f.n, $fila.seg, $T, $fila.P_pkg, $fila.carga, $fila.f_pcore, $fila.rpm
                if ($T -ge $TCorte) { "CORTE DE SEGURIDAD T=$T"; [Burn]::Stop(); $corte = $true; break }
                Start-Sleep -Milliseconds 900
            }
            [Burn]::Stop()
        }
    }
    finally {
        [Burn]::Stop()
        Set-ThrottleMax $ini.AC $ini.DC
        $fin = Get-ThrottleMax
        "`nPROCTHROTTLEMAX restaurado  AC=$($fin.AC) %  DC=$($fin.DC) %"
        $pc.Close()
    }

    "`n===== Resumen (ultimos 30 s de cada fase)"
    foreach ($f in $fases) {
        $c = $filas | Where-Object { $_.fase -eq $f.n } | Select-Object -Last 30
        if (-not $c) { continue }
        "{0,-11} T={1,5:N1} Tmax={2,3}  P={3,5:N1} W  carga={4,4:N0}%  fP={5,5:N0} MHz  rpm={6,5:N0} rpmMax={7}" -f $f.n,
            ($c.T_pkg | Measure-Object -Average).Average, ($c.T_pkg | Measure-Object -Maximum).Maximum,
            ($c.P_pkg | Measure-Object -Average).Average, ($c.carga | Measure-Object -Average).Average,
            ($c.f_pcore | Measure-Object -Average).Average, ($c.rpm | Measure-Object -Average).Average, ($c.rpm | Measure-Object -Maximum).Maximum
    }
} *>&1 | Tee-Object -FilePath $out

$filas | Export-Csv -Path $csv -NoTypeInformation -Encoding UTF8
