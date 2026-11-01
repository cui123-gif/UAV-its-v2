#requires -Version 5.1
# ================================================================
#  UAV-ITS v2 - 一键停止
#  结束占用 5173 / 8000 / 9000 的进程（含子进程树）
#
#  编码约定：本文件必须保存为 UTF-8 with BOM + CRLF。
#  PowerShell 5.1 读取无 BOM 的 .ps1 时会按 ANSI(936) 解码，中文会乱码。
# ================================================================

$ErrorActionPreference = 'Continue'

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

function Stop-PortListener {
    param([int]$Port)

    $pids = Get-PortPids -Port $Port
    if ($pids.Count -eq 0) {
        Write-Host ("  端口 {0} 未被占用，无需处理。" -f $Port) -ForegroundColor Gray
        return
    }

    foreach ($procId in $pids) {
        $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
        $name = if ($proc) { $proc.ProcessName } else { '(unknown)' }

        Write-Host ("  结束占用端口 {0} 的进程：PID {1} ({2})" -f $Port, $procId, $name) -ForegroundColor Yellow

        & taskkill.exe /PID $procId /T /F | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Host ("  [警告] 结束 PID {0} 失败：权限不足或进程已退出" -f $procId) -ForegroundColor DarkYellow
        }
    }
}

Write-Host ''
Write-Host '================================================================' -ForegroundColor Cyan
Write-Host ' UAV-ITS v2  一键停止' -ForegroundColor Cyan
Write-Host '================================================================' -ForegroundColor Cyan
Write-Host ''

Stop-PortListener -Port 5173
Stop-PortListener -Port 8000
Stop-PortListener -Port 9000

Write-Host ''
Write-Host ' 完成。' -ForegroundColor Green
Write-Host ''
Read-Host '按回车键关闭本窗口'
