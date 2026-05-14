$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$frontendDir = Join-Path $projectRoot "frontend"
$backendDir = Join-Path $projectRoot "backend"
$runtimeDir = Join-Path $projectRoot "output\runtime"
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"

$frontendPort = 3000
$backendPort = 5000

function Stop-ProjectProcess {
    param(
        [Parameter(Mandatory = $true)]
        [int[]]$ProcessIds
    )

    foreach ($targetProcessId in ($ProcessIds | Sort-Object -Unique)) {
        if ($targetProcessId -eq $PID) {
            continue
        }

        $process = Get-Process -Id $targetProcessId -ErrorAction SilentlyContinue
        if ($null -ne $process) {
            Write-Host "停止进程 $targetProcessId ($($process.ProcessName))"
            Stop-Process -Id $targetProcessId -Force -ErrorAction SilentlyContinue
        }
    }
}

function Get-ProjectProcessIds {
    $candidates = Get-CimInstance Win32_Process | Where-Object {
        $_.CommandLine -and (
            $_.CommandLine -match [regex]::Escape($projectRoot) -or
            $_.CommandLine -match "backend\\run\.py" -or
            $_.CommandLine -match "vite(\.js)?(\s|$)"
        )
    }

    $portOwners = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
        Where-Object { $_.LocalPort -in @($frontendPort, $backendPort) } |
        Select-Object -ExpandProperty OwningProcess -Unique

    return @(
        $candidates.ProcessId
        $portOwners
    ) | Where-Object { $_ } | Sort-Object -Unique
}

if (-not (Test-Path $pythonExe)) {
    throw "未找到虚拟环境 Python：$pythonExe"
}

if (-not (Test-Path $frontendDir)) {
    throw "未找到前端目录：$frontendDir"
}

if (-not (Test-Path $backendDir)) {
    throw "未找到后端目录：$backendDir"
}

New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null

$frontendOut = Join-Path $runtimeDir "frontend-session.out.log"
$frontendErr = Join-Path $runtimeDir "frontend-session.err.log"
$backendOut = Join-Path $runtimeDir "backend-session.out.log"
$backendErr = Join-Path $runtimeDir "backend-session.err.log"

Write-Host "清理项目相关进程..."
Stop-ProjectProcess -ProcessIds (Get-ProjectProcessIds)
Start-Sleep -Seconds 2

Write-Host "启动后端：http://127.0.0.1:$backendPort"
$backendProcess = Start-Process -FilePath $pythonExe `
    -ArgumentList ".\backend\run.py" `
    -WorkingDirectory $projectRoot `
    -RedirectStandardOutput $backendOut `
    -RedirectStandardError $backendErr `
    -WindowStyle Hidden `
    -PassThru

Start-Sleep -Seconds 3

try {
    $health = Invoke-WebRequest -Uri "http://127.0.0.1:$backendPort/health" -UseBasicParsing -TimeoutSec 10
    Write-Host "后端健康检查通过：$($health.StatusCode)"
}
catch {
    Write-Warning "后端健康检查失败，请检查日志：$backendErr"
}

Write-Host "启动前端：http://127.0.0.1:$frontendPort"
$frontendProcess = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev" `
    -WorkingDirectory $frontendDir `
    -RedirectStandardOutput $frontendOut `
    -RedirectStandardError $frontendErr `
    -WindowStyle Hidden `
    -PassThru

Start-Sleep -Seconds 5

$frontendReady = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
    Where-Object { $_.LocalPort -eq $frontendPort } |
    Select-Object -First 1

if ($frontendReady) {
    Write-Host "前端端口已监听：$frontendPort"
}
else {
    Write-Warning "前端端口未监听，请检查日志：$frontendErr"
}

Write-Host ""
Write-Host "已启动完成："
Write-Host "  前端: http://127.0.0.1:$frontendPort"
Write-Host "  后端: http://127.0.0.1:$backendPort"
Write-Host "  前端日志: $frontendOut"
Write-Host "  后端日志: $backendErr"
Write-Host "  前端 PID: $($frontendProcess.Id)"
Write-Host "  后端 PID: $($backendProcess.Id)"
