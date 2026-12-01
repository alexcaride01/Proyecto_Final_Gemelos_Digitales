# Fase 0 - Vigilancia del modo de Lenovo (Fn+Q). SOLO LECTURA. Ejecutar como administrador.
# Registra cada segundo el modo efectivo de Windows y las RPM, y captura los eventos WMI de Lenovo
# que se disparan al cambiar de modo. Resultado en docs\fase0_vigilancia_fnq.txt

param([int]$Segundos = 90)
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$out  = Join-Path $root 'docs\fase0_vigilancia_fnq.txt'

Add-Type -Namespace Win32 -Name Power -MemberDefinition '[DllImport("powrprof.dll")] public static extern uint PowerGetEffectiveOverlayScheme(out Guid g);'
$nombres = @{ '961cc777-2547-4f9d-8174-7d86181b8a7a' = 'Maxima eficiencia'; '00000000-0000-0000-0000-000000000000' = 'Equilibrado'; 'ded574b5-45a0-4f42-8737-46345c09c238' = 'Maximo rendimiento' }
function Get-Modo { $g = [Guid]::Empty; [void][Win32.Power]::PowerGetEffectiveOverlayScheme([ref]$g); $n = $nombres["$g"]; if (-not $n) { $n = "$g" }; $n }
$om = Get-CimInstance -Namespace root/wmi -ClassName LENOVO_OTHER_METHOD | Select-Object -First 1
function Get-Rpm { try { (Invoke-CimMethod -InputObject $om -MethodName GetFeatureValue -Arguments @{ IDs = [uint32]0x04030001 }).value } catch { 'ERR' } }

$clases = 'LENOVO_GAMEZONE_SMART_FAN_MODE_EVENT','LENOVO_GAMEZONE_THERMAL_MODE_EVENT','LENOVO_UTILITY_EVENT','LENOVO_GAMEZONE_SMART_FAN_SETTING_EVENT','LENOVO_AI_SCENARIO_TYPE_EVENT'
foreach ($c in $clases) {
    try { Register-CimIndicationEvent -Namespace root/wmi -ClassName $c -SourceIdentifier "ev_$c" -ErrorAction Stop | Out-Null } catch { "No se pudo suscribir a $c" | Out-File $out -Append }
}

& {
    "Fecha UTC: $((Get-Date).ToUniversalTime().ToString('o'))"
    "Modo al empezar: $(Get-Modo)"
    $prev = ''
    for ($i = 0; $i -lt $Segundos; $i++) {
        $m = Get-Modo; $r = Get-Rpm
        $marca = if ($m -ne $prev) { '  <-- CAMBIO' } else { '' }
        "{0}  modo={1,-20} rpm={2}{3}" -f (Get-Date).ToString('HH:mm:ss'), $m, $r, $marca
        $prev = $m
        foreach ($e in Get-Event -ErrorAction SilentlyContinue) {
            $ni = $e.SourceEventArgs.NewEvent
            $props = ($ni.CimInstanceProperties | Where-Object { $_.Name -notin 'SECURITY_DESCRIPTOR','TIME_CREATED','InstanceName','Active' } | ForEach-Object { "$($_.Name)=$($_.Value)" }) -join ' '
            "          EVENTO $($ni.CimClass.CimClassName)  $props"
            Remove-Event -EventIdentifier $e.EventIdentifier
        }
        Start-Sleep -Seconds 1
    }
    "Modo al terminar: $(Get-Modo)"
} *>&1 | Tee-Object -FilePath $out

Get-EventSubscriber | Unregister-Event
