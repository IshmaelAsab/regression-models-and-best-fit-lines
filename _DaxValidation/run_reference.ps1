<#
  Execute reference\queries\*.dax against the semantic model open in Power BI Desktop and write
  reference\<id>.csv (full precision, invariant culture) + reference\<id>.types.json + reference\_manifest.csv.
  Run with Windows PowerShell 5.1 (uses the ADOMD.NET client in the GAC):
      powershell -NoProfile -ExecutionPolicy Bypass -File run_reference.ps1 [-Port 61698]
  The port is discovered from the running msmdsrv.exe when not given.
#>
param([int]$Port = 0)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$ref = Join-Path $here "reference"
[void][System.Reflection.Assembly]::LoadWithPartialName("Microsoft.AnalysisServices.AdomdClient")
$inv = [System.Globalization.CultureInfo]::InvariantCulture

if ($Port -eq 0) {
    $procs = @(Get-Process msmdsrv -ErrorAction SilentlyContinue)
    if ($procs.Count -ne 1) { throw "Expected exactly one msmdsrv.exe (Power BI Desktop open with one file); found $($procs.Count). Pass -Port." }
    $Port = (Get-NetTCPConnection -OwningProcess $procs[0].Id -State Listen | Where-Object { $_.LocalAddress -eq "127.0.0.1" -or $_.LocalAddress -eq "::1" } | Select-Object -First 1).LocalPort
}
$conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$Port")
$conn.Open()
Write-Host "Connected to localhost:$Port ($($conn.Database))" -ForegroundColor Cyan

function Fmt($v) {
    if ($v -eq $null -or $v -is [System.DBNull]) { return "" }
    if ($v -is [double]) { return $v.ToString("R", $inv) }
    if ($v -is [decimal]) { return $v.ToString($inv) }
    if ($v -is [datetime]) { return $v.ToString("yyyy-MM-ddTHH:mm:ss", $inv) }
    if ($v -is [bool]) { return $(if ($v) { "true" } else { "false" }) }
    if ($v -is [string]) { return '"' + $v.Replace('"', '""') + '"' }
    return [System.Convert]::ToString($v, $inv)
}

$utf8 = New-Object System.Text.UTF8Encoding($false)
$manifest = @()
foreach ($q in Get-ChildItem (Join-Path $ref "queries") -Filter *.dax | Sort-Object Name) {
    $id = $q.BaseName
    $cmd = $conn.CreateCommand()
    $cmd.CommandText = [System.IO.File]::ReadAllText($q.FullName, $utf8)
    $cmd.CommandTimeout = 600
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $r = $cmd.ExecuteReader()
    $names = @(); $types = @{}
    for ($i = 0; $i -lt $r.FieldCount; $i++) {
        $n = $r.GetName($i); $names += $n; $types[$n] = $r.GetFieldType($i).Name
    }
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.AppendLine((($names | ForEach-Object { '"' + $_.Replace('"', '""') + '"' }) -join ","))
    $rows = 0
    while ($r.Read()) {
        $vals = for ($i = 0; $i -lt $r.FieldCount; $i++) { Fmt $r.GetValue($i) }
        [void]$sb.AppendLine(($vals -join ",")); $rows++
    }
    $r.Close(); $sw.Stop()
    $csv = Join-Path $ref "$id.csv"
    [System.IO.File]::WriteAllText($csv, $sb.ToString(), $utf8)
    [System.IO.File]::WriteAllText((Join-Path $ref "$id.types.json"), ($types | ConvertTo-Json), $utf8)
    $hash = (Get-FileHash $csv -Algorithm SHA256).Hash
    $manifest += [pscustomobject]@{ id = $id; rows = $rows; columns = $names.Count; ms = $sw.ElapsedMilliseconds; sha256 = $hash; query_sha256 = (Get-FileHash $q.FullName -Algorithm SHA256).Hash; executed_utc = (Get-Date).ToUniversalTime().ToString("s") }
    Write-Host ("{0}: {1} rows x {2} cols in {3} ms" -f $id, $rows, $names.Count, $sw.ElapsedMilliseconds)
}
$conn.Close()
$manifest | Export-Csv (Join-Path $ref "_manifest.csv") -NoTypeInformation -Encoding UTF8
Write-Host "Done." -ForegroundColor Green
