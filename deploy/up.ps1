#requires -Version 5.1
param([switch]$NoBuild)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$envPath = Join-Path $repoRoot '.env'

function New-RandomHex([int]$byteCount) {
    $bytes = New-Object byte[] $byteCount
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) }
    finally { $rng.Dispose() }
    return ([System.BitConverter]::ToString($bytes) -replace '-', '').ToLowerInvariant()
}

function Get-DotEnvValue([string]$Path, [string]$Key) {
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    foreach ($line in [System.IO.File]::ReadAllLines($Path)) {
        $text = $line.Trim()
        if ($text.StartsWith($Key + '=')) { return $text.Substring($Key.Length + 1).Trim() }
    }
    return $null
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker is not installed or not available on PATH.'
}

if (-not (Test-Path -LiteralPath $envPath)) {
    $adminPassword = 'A' + (New-RandomHex 16)
    $lines = @(
        ('MYSQL_ROOT_PASSWORD=' + (New-RandomHex 24))
        ('MYSQL_PASSWORD=' + (New-RandomHex 24))
        ('JWT_SECRET=' + (New-RandomHex 32))
        ('BOOTSTRAP_ADMIN_PASSWORD=' + $adminPassword)
        'VITE_TENCENT_MAP_KEY='
    )
    [System.IO.File]::WriteAllLines($envPath, $lines, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host 'Created .env with random credentials. Initial administrator: admin'
    Write-Host ('Initial administrator password: ' + $adminPassword)
    Write-Host 'Save the initial password securely; change it at first login.'
}

# 前端容器按 deploy/certs 下是否有证书自动选 HTTPS 或 HTTP 模式，这里只做上线前提示
$certDir = Join-Path $repoRoot 'deploy\certs'
$tlsReady = (Test-Path -LiteralPath (Join-Path $certDir 'fullchain.pem')) -and
            (Test-Path -LiteralPath (Join-Path $certDir 'privkey.pem'))
$httpPort = Get-DotEnvValue $envPath 'HTTP_PORT'
$httpsPort = Get-DotEnvValue $envPath 'HTTPS_PORT'
if (-not $httpPort) { $httpPort = '80' }
if (-not $httpsPort) { $httpsPort = '443' }

if (-not $tlsReady) {
    Write-Warning 'deploy\certs 下缺少 fullchain.pem / privkey.pem，前端将以明文 HTTP 模式启动。内网演示可接受；公网实例请先放证书，见 deploy\生产上线清单.md 第 3 节。'
}
if (-not (Get-DotEnvValue $envPath 'VITE_TENCENT_MAP_KEY')) {
    Write-Warning 'VITE_TENCENT_MAP_KEY 为空：地图看板与航线规划没有底图，其余页面不受影响。'
}

Push-Location $repoRoot
try {
    & docker compose config --quiet
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose configuration is invalid.' }
    if ($NoBuild) { & docker compose up -d }
    else { & docker compose up -d --build }
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose startup failed.' }
    if ($tlsReady) {
        Write-Host ('System endpoint: https://localhost:' + $httpsPort + '/  (HTTP ' + $httpPort + ' 只用于跳转与证书校验)')
    } else {
        Write-Host ('System endpoint: http://localhost:' + $httpPort + '/  (明文模式，勿用于公网)')
    }
}
finally { Pop-Location }
