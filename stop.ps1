#requires -Version 5.1
# Stop only launcher-owned service windows recorded by start.ps1.
$ErrorActionPreference = 'Stop'
$pidFile = Join-Path $PSScriptRoot '.run\pids.json'
if (-not (Test-Path -LiteralPath $pidFile)) {
    Write-Host 'No launcher-owned services were recorded.'
    exit 0
}

$entries = @(Get-Content -LiteralPath $pidFile -Raw -Encoding UTF8 | ConvertFrom-Json)
foreach ($entry in $entries) {
    $serviceProcess = Get-Process -Id ([int]$entry.pid) -ErrorAction SilentlyContinue
    if (-not $serviceProcess) { continue }
    $expected = [datetime]::Parse($entry.started_at).ToUniversalTime()
    $actual = $serviceProcess.StartTime.ToUniversalTime()
    $expectedName = if ($entry.name) { [string]$entry.name } else { 'cmd' }
    if ($expectedName -notin @('cmd', 'python', 'node') -or
        $serviceProcess.ProcessName -ne $expectedName -or
        [math]::Abs(($actual - $expected).TotalSeconds) -gt 3) {
        Write-Warning ("Skipped PID {0}: process identity no longer matches." -f $entry.pid)
        continue
    }
    & taskkill.exe /PID ([int]$entry.pid) /T /F | Out-Null
}
Remove-Item -LiteralPath $pidFile -Force
Write-Host 'Stopped launcher-owned services.'
