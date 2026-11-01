#requires -Version 5.1
# ================================================================
#  UAV-ITS v2 - 一键启动（Windows 10 / 11，PowerShell 5.1）
#  后端 :9000 / AI 服务 :8000 / 前端 :5173
#
#  编码约定：本文件必须保存为 UTF-8 with BOM + CRLF。
#  PowerShell 5.1 读取无 BOM 的 .ps1 时会按 ANSI(936) 解码，中文会乱码。
# ================================================================

$ErrorActionPreference = 'Continue'

$root     = $PSScriptRoot
$backend  = Join-Path $root 'backend'
$aisvc    = Join-Path $root 'ai-service'
$frontend = Join-Path $root 'frontend'

function Write-Section {
    param([string]$Text)
    Write-Host ''
    Write-Host ('=== ' + $Text + ' ===') -ForegroundColor Cyan
}

# ------------------------------------------------------------
#  取占用某端口的监听进程 PID（去重，排除 0..4）
#  优先 Get-NetTCPConnection，异常时回退 netstat 解析
# ------------------------------------------------------------
function Get-PortPids {
    param([int]$Port)

    $result = @()

    try {
        $conns = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction Stop
        if ($conns) {
            $result = @($conns | Select-Object -ExpandProperty OwningProcess -Unique | Where-Object { $_ -gt 4 })
        }
    }
    catch {
        # 回退方案：解析 netstat -ano 输出
        # 中文 Windows 列序：协议(1) 本地地址(2) 外部地址(3) 状态(4) PID(5)
        $pattern = ':' + $Port + '\s'
        $lines = @(netstat -ano | Select-String -Pattern $pattern | Select-String -Pattern 'LISTENING')
        foreach ($line in $lines) {
            $tokens = $line.Line.Trim() -split '\s+'
            if ($tokens.Count -ge 5) {
                $pidText = $tokens[4]
                if ($pidText -match '^\d+$') {
                    $value = [int]$pidText
                    if ($value -gt 4) { $result += $value }
                }
            }
        }
        if ($result.Count -gt 0) { $result = @($result | Sort-Object -Unique) }
    }

    return @($result)
}

# ------------------------------------------------------------
#  结束占用指定端口的进程（含子进程树）
# ------------------------------------------------------------
function Stop-PortListener {
    param([int]$Port)

    $pids = Get-PortPids -Port $Port
    if ($pids.Count -eq 0) {
        Write-Host ("  端口 {0} 空闲，无需处理" -f $Port) -ForegroundColor Gray
        return
    }

    foreach ($procId in $pids) {
        $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
        $name = if ($proc) { $proc.ProcessName } else { '(unknown)' }

        Write-Host ("  结束占用端口 {0} 的进程：PID {1} ({2})" -f $Port, $procId, $name) -ForegroundColor Yellow

        # /T 同时终止子进程树（vite 的 esbuild、uvicorn --reload 的子进程）
        & taskkill.exe /PID $procId /T /F | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Host ("  [警告] 结束 PID {0} 失败：权限不足或进程已退出" -f $procId) -ForegroundColor DarkYellow
        }
    }
}

# ------------------------------------------------------------
#  等待端口进入 LISTENING 状态
# ------------------------------------------------------------
function Wait-Port {
    param(
        [int]$Port,
        [int]$MaxSeconds = 30
    )

    for ($i = 0; $i -lt $MaxSeconds; $i++) {
        $pids = Get-PortPids -Port $Port
        if ($pids.Count -gt 0) {
            Write-Host ("  端口 {0} 已就绪" -f $Port) -ForegroundColor Green
            return $true
        }
        Start-Sleep -Seconds 1
    }

    Write-Host ("  [警告] 端口 {0} 在 {1} 秒内未就绪，请检查对应窗口的报错" -f $Port, $MaxSeconds) -ForegroundColor Yellow
    return $false
}

# ------------------------------------------------------------
#  在新窗口启动一个服务
# ------------------------------------------------------------
function Start-ServiceWindow {
    param(
        [string]$Title,
        [string]$WorkDir,
        [string]$Command
    )

    # 用 cmd 的 title 命令设置窗口标题；用 & 而非 &&，避免 title 失败影响主命令
    $arg = 'title ' + $Title + ' & ' + $Command
    Start-Process -FilePath 'cmd.exe' -WorkingDirectory $WorkDir -ArgumentList '/k', $arg | Out-Null
    Write-Host ("  已启动：{0}" -f $Title) -ForegroundColor Green
}

# ============================================================
Write-Host ''
Write-Host '================================================================' -ForegroundColor Cyan
Write-Host ' UAV-ITS v2  一键启动' -ForegroundColor Cyan
Write-Host ' 后端 :9000 / AI 服务 :8000 / 前端 :5173' -ForegroundColor Cyan
Write-Host '================================================================' -ForegroundColor Cyan

# ---------- 1/5 释放端口 ----------
Write-Section '1/5 释放端口 9000 / 8000 / 5173'
Stop-PortListener -Port 9000
Stop-PortListener -Port 8000
Stop-PortListener -Port 5173

# ---------- 2/5 MySQL ----------
Write-Section '2/5 检查 MySQL 服务'
$mysqlSvc = $null
foreach ($candidate in @('MySQL', 'MySQL80', 'MySQL90', 'MySQL95', 'MySQL57', 'MySQL81')) {
    $svc = Get-Service -Name $candidate -ErrorAction SilentlyContinue
    if ($svc) {
        $mysqlSvc = $svc
        break
    }
}

if (-not $mysqlSvc) {
    Write-Host '  [警告] 未找到 MySQL 服务（已尝试 MySQL/MySQL80/MySQL90/MySQL95/MySQL57）' -ForegroundColor Yellow
    Write-Host '         后端可能连不上数据库，但不影响前端与 AI 服务启动。' -ForegroundColor Yellow
}
elseif ($mysqlSvc.Status -ne 'Running') {
    Write-Host ("  正在启动服务 {0} ..." -f $mysqlSvc.Name)
    try {
        Start-Service -Name $mysqlSvc.Name -ErrorAction Stop
        Write-Host ("  MySQL 服务 {0} 已启动" -f $mysqlSvc.Name) -ForegroundColor Green
    }
    catch {
        Write-Host '  [警告] 启动 MySQL 失败。请以管理员身份运行本脚本，或手动启动服务。' -ForegroundColor Yellow
        Write-Host '         （不阻断后续启动）' -ForegroundColor Yellow
    }
}
else {
    Write-Host ("  MySQL 服务 {0} 已在运行" -f $mysqlSvc.Name) -ForegroundColor Green
}

# ---------- 3/5 后端依赖 ----------
Write-Section '3/5 检查后端虚拟环境'
$backendPy = Join-Path $backend '.venv\Scripts\python.exe'
if (-not (Test-Path $backendPy)) {
    Write-Host '  首次运行：创建虚拟环境并安装依赖 ...'
    Push-Location $backend
    & python -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        Write-Host '  [错误] python -m venv 失败，请确认 python 已在 PATH 中。' -ForegroundColor Red
        Pop-Location
        Read-Host '按回车键退出'
        exit 1
    }
    & $backendPy -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple
    & $backendPy -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    Pop-Location
}
else {
    Write-Host '  后端 .venv 已存在，跳过安装。' -ForegroundColor Green
}

# ---------- 4/5 启动后端与 AI 服务 ----------
Write-Section '4/5 启动后端与 AI 服务'
Start-ServiceWindow -Title 'UAV-ITS Backend :9000' -WorkDir $backend `
    -Command '.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 9000'

$aiPy = 'python'
if (Test-Path (Join-Path $aisvc '.venv\Scripts\python.exe')) {
    $aiPy = '.venv\Scripts\python.exe'
}
Start-ServiceWindow -Title 'UAV-ITS AI-Service :8000' -WorkDir $aisvc `
    -Command ($aiPy + ' -m uvicorn app:app --host 127.0.0.1 --port 8000')

Write-Host '  等待后端就绪 ...'
Wait-Port -Port 9000 -MaxSeconds 30 | Out-Null
Write-Host '  等待 AI 服务就绪 ...'
Wait-Port -Port 8000 -MaxSeconds 30 | Out-Null

# ---------- 5/5 前端 ----------
Write-Section '5/5 启动前端'
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Write-Host '  首次运行：npm install ...'
    Push-Location $frontend
    & npm install
    if ($LASTEXITCODE -ne 0) {
        Write-Host '  [错误] npm install 失败。' -ForegroundColor Red
        Pop-Location
        Read-Host '按回车键退出'
        exit 1
    }
    Pop-Location
}
else {
    Write-Host '  前端 node_modules 已存在，跳过安装。' -ForegroundColor Green
}

Start-ServiceWindow -Title 'UAV-ITS Frontend :5173' -WorkDir $frontend -Command 'npm run dev'

Write-Host '  等待前端就绪 ...'
Wait-Port -Port 5173 -MaxSeconds 30 | Out-Null

Write-Host ''
Write-Host '================================================================' -ForegroundColor Cyan
Write-Host ' 启动完成，访问地址：' -ForegroundColor Cyan
Write-Host '   前端        http://127.0.0.1:5173/' -ForegroundColor White
Write-Host '   后端文档    http://127.0.0.1:9000/docs' -ForegroundColor White
Write-Host '   AI 健康检查 http://127.0.0.1:8000/health' -ForegroundColor White
Write-Host '================================================================' -ForegroundColor Cyan
Write-Host ' 关闭方式：关掉三个窗口，或运行 stop.ps1 / stop.bat' -ForegroundColor Cyan
Write-Host ''
Read-Host '按回车键关闭本窗口'
