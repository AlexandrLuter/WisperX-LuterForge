$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($env:WX_UV_EXE)) {
    throw "WX_UV_EXE is not set."
}

$installDir = Split-Path -Parent $env:WX_UV_EXE
$workDir = Join-Path $env:TEMP ("wisperx-luterforge-uv-" + [guid]::NewGuid().ToString("N"))
$zipPath = Join-Path $workDir "uv.zip"
$url = "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"

New-Item -ItemType Directory -Force -Path $installDir | Out-Null
New-Item -ItemType Directory -Force -Path $workDir | Out-Null

try {
    if ($env:WX_LANG -eq "ru") { Write-Host "[НАСТРОЙКА] Загрузка uv с GitHub..." } else { Write-Host "[BOOTSTRAP] Downloading uv from GitHub releases..." }
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zipPath -TimeoutSec 300

    if ($env:WX_LANG -eq "ru") { Write-Host "[НАСТРОЙКА] Распаковка uv..." } else { Write-Host "[BOOTSTRAP] Extracting uv..." }
    Expand-Archive -LiteralPath $zipPath -DestinationPath $workDir -Force

    $uvExe = Get-ChildItem -LiteralPath $workDir -Recurse -Filter "uv.exe" | Select-Object -First 1
    if (-not $uvExe) {
        throw "uv.exe was not found in downloaded archive."
    }

    Copy-Item -LiteralPath $uvExe.FullName -Destination (Join-Path $installDir "uv.exe") -Force

    $uvxExe = Get-ChildItem -LiteralPath $workDir -Recurse -Filter "uvx.exe" | Select-Object -First 1
    if ($uvxExe) {
        Copy-Item -LiteralPath $uvxExe.FullName -Destination (Join-Path $installDir "uvx.exe") -Force
    }

    & (Join-Path $installDir "uv.exe") --version
    if ($LASTEXITCODE -ne 0) { throw "The downloaded uv.exe failed to start." }
}
finally {
    Remove-Item -LiteralPath $workDir -Recurse -Force -ErrorAction SilentlyContinue
}
