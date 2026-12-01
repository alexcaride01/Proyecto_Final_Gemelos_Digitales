# Fase 0 - Diagnostico de viabilidad (SOLO LECTURA)
# Ejecutar en PowerShell COMO ADMINISTRADOR:
#   powershell -ExecutionPolicy Bypass -File ".\src\fase0\diagnostico_admin.ps1"
# Solo llama a metodos Get*/IsSupport* de la interfaz WMI de Lenovo. No cambia nada.
# El resultado se guarda en docs\fase0_diagnostico_admin.txt

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$out = Join-Path $root 'docs\fase0_diagnostico_admin.txt'
New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null

function Section($t) { "`n===== $t" }

& {
    Section 'Contexto'
    "Fecha UTC: $((Get-Date).ToUniversalTime().ToString('o'))"
    "Administrador: $(([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator))"
    $bat = Get-CimInstance Win32_Battery; "BatteryStatus (2 = enchufado): $($bat.BatteryStatus)  Carga: $($bat.EstimatedChargeRemaining) %"

    Section 'MSAcpi_ThermalZoneTemperature (decimas de Kelvin)'
    try { Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction Stop |
          ForEach-Object { "$($_.InstanceName)  $([math]::Round($_.CurrentTemperature/10 - 273.15,1)) C" } } catch { "Error: $($_.Exception.Message)" }

    Section 'LENOVO_GAMEZONE_DATA (metodos de lectura)'
    try {
        $gz = Get-CimInstance -Namespace root/wmi -ClassName LENOVO_GAMEZONE_DATA -ErrorAction Stop | Select-Object -First 1
        "Instancia: $($gz.InstanceName)  Active: $($gz.Active)"
        $metodos = 'GetVersion','GetProductInfo','GetHardwareInfoSupportVersion','GetThermalTableID',
                   'GetFanCount','GetFan1Speed','GetFan2Speed','GetFanMaxSpeed',
                   'IsSupportFanCooling','GetFanCoolingStatus',
                   'IsSupportSmartFan','GetSmartFanMode','GetSmartFanSetting','GetThermalMode','GetIntelligentSubMode',
                   'GetCPUTemp','GetGPUTemp','GetIRTemp','GetTriggerTemperatureValue','GetCpuFrequency',
                   'GetGPUPow','IsSupportCpuOC','IsBIOSSupportOC','GetBIOSOCMode','IsSupportIGPUMode','GetPowerChargeMode'
        foreach ($m in $metodos) {
            try { $r = Invoke-CimMethod -InputObject $gz -MethodName $m -ErrorAction Stop; "{0,-30} {1}" -f $m, $r.Data }
            catch { "{0,-30} ERROR {1}" -f $m, $_.Exception.Message }
        }

        Section 'Muestreo 20 s (CPU temp, fan1, fan2, modo, carga CPU, frecuencia)'
        for ($i = 0; $i -lt 20; $i++) {
            $t  = (Invoke-CimMethod -InputObject $gz -MethodName GetCPUTemp).Data
            $f1 = (Invoke-CimMethod -InputObject $gz -MethodName GetFan1Speed).Data
            $f2 = (Invoke-CimMethod -InputObject $gz -MethodName GetFan2Speed).Data
            $md = (Invoke-CimMethod -InputObject $gz -MethodName GetSmartFanMode).Data
            $p  = Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation -Filter "Name='_Total'"
            "{0}  T={1}  F1={2}  F2={3}  modo={4}  carga={5}%  frec={6} MHz" -f (Get-Date).ToString('HH:mm:ss'), $t, $f1, $f2, $md, $p.PercentProcessorUtility, $p.ProcessorFrequency
            Start-Sleep -Seconds 1
        }
    } catch { "Error: $($_.Exception.Message)" }

    Section 'LENOVO_CAPABILITY_DATA_00'
    try { Get-CimInstance -Namespace root/wmi -ClassName LENOVO_CAPABILITY_DATA_00 -ErrorAction Stop |
          ForEach-Object { "IDs=0x{0:X8}  Capability={1}  Default={2}" -f $_.IDs, $_.Capability, $_.DefaultValue } } catch { "Error: $($_.Exception.Message)" }

    Section 'LENOVO_OTHER_METHOD (instancia)'
    try { Get-CimInstance -Namespace root/wmi -ClassName LENOVO_OTHER_METHOD -ErrorAction Stop | ForEach-Object { "$($_.InstanceName) Active=$($_.Active)" } } catch { "Error: $($_.Exception.Message)" }
} *>&1 | Tee-Object -FilePath $out

"`nGuardado en $out"
