$devices = Get-NetAdapter -Physical | Where-Object Status -eq 'Up'
$addresses = foreach ($nic in $devices) {
    $cfg = Get-NetIPConfiguration -InterfaceIndex $nic.ifIndex
    if ($cfg.IPv4DefaultGateway) {
        foreach ($ip in $cfg.IPv4Address.IPAddress) {
            if ($ip -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)') {
                [pscustomobject]@{ Address=$ip; Wireless=($nic.InterfaceType -eq 71) }
            }
        }
    }
}
$env:UAV_DEMO_IP = ($addresses | Sort-Object Wireless -Descending | Select-Object -First 1).Address
if (!$env:UAV_DEMO_IP) { throw '请先连接演示用 Wi-Fi 或有线局域网。' }
$lanUrl = "https://$($env:UAV_DEMO_IP):18443"
$ssl = (Get-Command openssl.exe -ErrorAction SilentlyContinue).Source
if (!$ssl) { $ssl = 'D:\miniconda\Library\bin\openssl.exe' }
if (!(Test-Path $ssl)) { throw '未找到 OpenSSL。' }
$dir = Join-Path (Split-Path -Parent $PSScriptRoot) 'tmp\lan-tls'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$crt = Join-Path $dir 'lan.crt'
$key = Join-Path $dir 'lan.key'
$renew = !(Test-Path $crt) -or !(Test-Path $key)
if (!$renew) {
    $cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($crt)
    $renew = $cert.Subject -ne "CN=$env:UAV_DEMO_IP" -or $cert.NotAfter -lt (Get-Date).AddDays(1)
}
if ($renew) {
    & $ssl req -config "$PSScriptRoot\lan-openssl.cnf" -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 90 -subj "/CN=$env:UAV_DEMO_IP" -addext "subjectAltName=IP:$env:UAV_DEMO_IP" -addext 'basicConstraints=critical,CA:FALSE' -addext 'extendedKeyUsage=serverAuth' -keyout $key -out $crt
    if ($LASTEXITCODE -ne 0) { throw '生成局域网证书失败。' }
}
$fingerprint = (& $ssl x509 -in $crt -noout -fingerprint -sha256) -replace '.*=', ''
if (!$fingerprint) { throw '读取局域网证书失败。' }
$compose += @('-f','deploy/lan-demo.yml')

