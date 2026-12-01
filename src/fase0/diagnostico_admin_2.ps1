# Fase 0 - Diagnostico 2 (SOLO LECTURA). Ejecutar como administrador.
# Prueba la interfaz LENOVO_OTHER_METHOD.GetFeatureValue y las tablas de capacidades.
# Solo llama a metodos Get*. No cambia nada. Resultado en docs\fase0_diagnostico_admin_2.txt

$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$out = Join-Path $root 'docs\fase0_diagnostico_admin_2.txt'

function Get-Feature($om, [uint32]$id) {
    try { $r = Invoke-CimMethod -InputObject $om -MethodName GetFeatureValue -Arguments @{ IDs = $id } -ErrorAction Stop; return "$($r.value)" }
    catch { return "ERR" }
}

& {
    "Fecha UTC: $((Get-Date).ToUniversalTime().ToString('o'))"
    $bat = Get-CimInstance Win32_Battery; "BatteryStatus (2 = enchufado): $($bat.BatteryStatus)"

    foreach ($c in 'LENOVO_CAPABILITY_DATA_01','LENOVO_DISCRETE_DATA','LENOVO_FAN_TEST_DATA','LENOVO_INTELLIGENT_OP_LIST','LENOVO_UTILITY_DATA') {
        "`n===== $c"
        try { Get-CimInstance -Namespace root/wmi -ClassName $c -ErrorAction Stop | ForEach-Object {
                $o = $_; ($o.CimInstanceProperties | Where-Object { $_.Name -notin 'InstanceName','Active' } |
                  ForEach-Object { if ($_.Name -eq 'IDs') { 'IDs=0x{0:X8}' -f $_.Value } else { "$($_.Name)=$($_.Value -join ',')" } }) -join '  ' }
        } catch { "Error: $($_.Exception.Message)" }
    }

    $om = Get-CimInstance -Namespace root/wmi -ClassName LENOVO_OTHER_METHOD | Select-Object -First 1

    "`n===== GetFeatureValue sobre IDs de LENOVO_CAPABILITY_DATA_00 y candidatos"
    $ids = @()
    try { $ids += Get-CimInstance -Namespace root/wmi -ClassName LENOVO_CAPABILITY_DATA_00 | ForEach-Object { [uint32]$_.IDs } } catch {}
    # Candidatos conocidos de la interfaz Lenovo (temperaturas, ventiladores, modos)
    $ids += 0x04010000,0x04020000,0x04030000,0x04040000,0x04050000,0x04060000,
            0x05010000,0x05020000,0x05030000,0x05040000,0x05050000,0x05060000,
            0x00070000,0x00090000,0x000F0000,0x00010000
    foreach ($id in ($ids | Sort-Object -Unique)) { "IDs=0x{0:X8}  value={1}" -f $id, (Get-Feature $om $id) }

    "`n===== Muestreo 20 s de los IDs que devuelven valor"
    $vivos = $ids | Sort-Object -Unique | Where-Object { (Get-Feature $om $_) -ne 'ERR' }
    "Columnas: " + (($vivos | ForEach-Object { '0x{0:X8}' -f $_ }) -join ' ')
    for ($i = 0; $i -lt 20; $i++) {
        $p = Get-CimInstance Win32_PerfFormattedData_Counters_ProcessorInformation -Filter "Name='_Total'"
        $vals = $vivos | ForEach-Object { Get-Feature $om $_ }
        "{0}  carga={1}%  frec={2}  |  {3}" -f (Get-Date).ToString('HH:mm:ss'), $p.PercentProcessorUtility, $p.ProcessorFrequency, ($vals -join ' ')
        Start-Sleep -Seconds 1
    }
} *>&1 | Tee-Object -FilePath $out
