param([switch]$Lan, [switch]$Stop, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$compose = @('compose','--project-directory','.','--env-file','tmp/rehearsal.env','-p','uav-rehearsal','-f','tmp/rehearsal.yml')
if (!(Get-Command docker -ErrorAction SilentlyContinue)) { throw '请先安装 Docker Desktop。' }
function Test-LocalEngine {
    try { $info = & docker info --format '{{.ServerVersion}}' 2>$null } catch { return $false }
    return ($LASTEXITCODE -eq 0 -and $info)
}
if (!(Test-LocalEngine)) {
    if ($Stop) { throw 'Docker 未运行。' }
    $desktop = @("$env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe","$env:ProgramFiles\Docker\Docker\Docker Desktop.exe") |
        Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (!$desktop) { throw '请启动 Docker Desktop 后重试。' }
    Write-Host '正在启动 Docker Desktop，请稍候…'
    if (!(Get-Process 'Docker Desktop' -ErrorAction SilentlyContinue)) {
        Start-Process -FilePath $desktop -WindowStyle Hidden
    }
    $until = (Get-Date).AddMinutes(3)
    while (!(Test-LocalEngine)) {
        if ((Get-Date) -gt $until) { throw 'Docker 未就绪，请检查 Docker Desktop 和 WSL 2。' }
        Start-Sleep -Seconds 3
    }
}
foreach ($file in 'tmp/rehearsal.env','tmp/rehearsal.yml') {
    if (!(Test-Path -LiteralPath $file)) { throw "缺少 $file，请按 docs/三角色演示.md 恢复演示环境。" }
}
if ($Stop) {
    & docker @compose stop
    exit $LASTEXITCODE
}
if ($Lan) { . "$PSScriptRoot\deploy\lan-demo.ps1" }
# Rebuild only application images so the demo cannot reuse stale API routes.
& docker @compose build backend frontend
if ($LASTEXITCODE -ne 0) { throw 'Backend/frontend image build failed.' }
& docker @compose up -d
if ($LASTEXITCODE -ne 0) { throw '启动失败，请检查上方 Docker 输出。' }
if ($Lan -and $renew) {
    & docker @compose exec -T frontend nginx -s reload
    if ($LASTEXITCODE -ne 0) { throw '载入新证书失败。' }
}
$site = 'http://127.0.0.1:18080'
$until = (Get-Date).AddMinutes(2)
do {
    try {
        $backend = Invoke-RestMethod "$site/api/health" -TimeoutSec 4
        $page = Invoke-WebRequest "$site/login" -UseBasicParsing -TimeoutSec 4
        $ai = & docker @compose exec -T ai-service python -c "import json,urllib.request as u;print(json.load(u.urlopen('http://localhost:8000/health',timeout=4))['model_loaded'])" 2>$null
        if ($backend.env -eq 'prod' -and $page.StatusCode -eq 200 -and $ai -eq 'True') {
            Write-Host "系统已就绪 $site/login" -ForegroundColor Green
            Write-Host "五个演示账号保存在 $PSScriptRoot\tmp\演示账号.json"
            if ($Lan) {
                $check = & backend\.venv\Scripts\python.exe -c "import ssl,sys,urllib.request as u; print(u.build_opener(u.ProxyHandler({}),u.HTTPSHandler(context=ssl.create_default_context(cafile=sys.argv[1]))).open(sys.argv[2],timeout=5).status)" $crt "$lanUrl/api/health"
                if ($LASTEXITCODE -ne 0 -or $check -ne '200') { throw '局域网入口尚未就绪' }
                $note = @("其他电脑使用 $lanUrl/login","自签名证书 SHA-256 指纹","$fingerprint","请核对指纹后再登录。请勿分享密钥或管理员口令。")
                $note | Set-Content -LiteralPath 'tmp/局域网演示地址.txt' -Encoding UTF8
                $note | Write-Host -ForegroundColor Cyan
            }
            if (!$NoBrowser) { Start-Process "$site/login" }
            exit 0
        }
    } catch { Write-Host '等待巡检服务就绪…' }
    Start-Sleep -Seconds 3
} while ((Get-Date) -lt $until)
& docker @compose ps
throw '服务尚未就绪，请检查 Docker Desktop 中 uav-rehearsal 的日志。'

