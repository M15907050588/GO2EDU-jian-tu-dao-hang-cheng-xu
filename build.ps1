$ErrorActionPreference = "Stop"

if ($env:OS -ne "Windows_NT") {
    throw "此脚本只能在 Windows 上构建 Go2EduPatrol.exe。"
}

$pythonCommand = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCommand) {
    throw "未找到 python。请安装 Python 3.10 或更高版本，并确认已加入 PATH。"
}

$versionOutput = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
if ($LASTEXITCODE -ne 0) {
    throw "无法读取 Python 版本。请检查 Python 安装。"
}
$versionParts = $versionOutput.Trim().Split(".")
if ([int]$versionParts[0] -lt 3 -or ([int]$versionParts[0] -eq 3 -and [int]$versionParts[1] -lt 10)) {
    throw "需要 Python 3.10 或更高版本；当前版本为 $versionOutput。"
}

$requirementsPath = Join-Path $PSScriptRoot "requirements-build.txt"
$expectedVersion = (Get-Content -LiteralPath $requirementsPath |
    Where-Object { $_ -match '^pyinstaller==' } |
    ForEach-Object { ($_ -split '==', 2)[1].Trim() } |
    Select-Object -First 1)
if (-not $expectedVersion) {
    throw "requirements-build.txt 中未找到固定的 PyInstaller 版本。"
}

$installedVersion = & python -c "from importlib.metadata import version; print(version('pyinstaller'))" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "未安装 PyInstaller。请先运行：python -m pip install -r requirements-build.txt"
}
if ($installedVersion.Trim() -ne $expectedVersion) {
    throw "PyInstaller 版本不匹配：当前 $($installedVersion.Trim())，要求 $expectedVersion。请运行：python -m pip install -r requirements-build.txt"
}

& python -c "import tkinter"
if ($LASTEXITCODE -ne 0) {
    throw "当前 Python 不包含 Tkinter。请安装包含 Tcl/Tk 的 Python 发行版。"
}

Push-Location $PSScriptRoot
try {
    & python -m PyInstaller `
        --noconfirm `
        --clean `
        --onefile `
        --windowed `
        --name Go2EduPatrol `
        --distpath (Join-Path $PSScriptRoot "dist") `
        --workpath (Join-Path $PSScriptRoot "build") `
        --specpath (Join-Path $PSScriptRoot "build") `
        (Join-Path $PSScriptRoot "main.py")
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller 构建失败，退出码：$LASTEXITCODE。"
    }
}
finally {
    Pop-Location
}

$outputPath = Join-Path $PSScriptRoot "dist\Go2EduPatrol.exe"
if (-not (Test-Path -LiteralPath $outputPath -PathType Leaf)) {
    throw "构建结束但未找到预期产物：$outputPath"
}

Write-Host "构建成功：$outputPath"
