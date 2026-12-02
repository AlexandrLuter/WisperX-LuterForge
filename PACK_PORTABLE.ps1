param(
    [string]$OutputPath = ""
)

$ErrorActionPreference = "Stop"
if ($env:WX_PACK_LOG) { Start-Transcript -LiteralPath $env:WX_PACK_LOG | Out-Null }

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectName = Split-Path -Leaf $ProjectRoot
if ([string]::IsNullOrWhiteSpace($ProjectName)) {
    $ProjectName = "WisperX LuterForge"
}

if ([string]::IsNullOrWhiteSpace($OutputPath)) {
    $OutputPath = Join-Path $ProjectRoot "WisperX-LuterForge-portable-minimal.zip"
}

$OutputPath = [System.IO.Path]::GetFullPath($OutputPath)
$stageRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("wisperx-luterforge-pack-" + [guid]::NewGuid().ToString("N"))
$stageProject = Join-Path $stageRoot $ProjectName

function Copy-RequiredItem {
    param(
        [Parameter(Mandatory = $true)]
        [string]$RelativePath
    )

    $source = Join-Path $ProjectRoot $RelativePath
    if (-not (Test-Path -LiteralPath $source)) {
        throw "Required item is missing: $RelativePath"
    }

    $destination = Join-Path $stageProject $RelativePath
    $destinationParent = Split-Path -Parent $destination
    New-Item -ItemType Directory -Force -Path $destinationParent | Out-Null
    Copy-Item -LiteralPath $source -Destination $destination -Recurse -Force
}

function New-PortableDirectory {
    param(
        [Parameter(Mandatory = $true)]
        [string]$RelativePath
    )

    New-Item -ItemType Directory -Force -Path (Join-Path $stageProject $RelativePath) | Out-Null
}

try {
    if ($env:WX_LANG -eq "ru") { Write-Host "[АРХИВ] Проект: $ProjectRoot" } else { Write-Host "[PACK] Project: $ProjectRoot" }
    if ($env:WX_LANG -eq "ru") { Write-Host "[АРХИВ] Файл: $OutputPath" } else { Write-Host "[PACK] Output:  $OutputPath" }

    New-Item -ItemType Directory -Force -Path $stageProject | Out-Null

    $rootItems = @(
        ".gitignore",
        "README.md",
        "README.ru.md",
        "ACCESSIBILITY.md",
        "assets",
        "config.example.json",
        "START.bat",
        "START_LISTENER.bat",
        "START_MCP.bat",
        "SETUP_MCP.bat",
        "PACK_PORTABLE.bat",
        "PACK_PORTABLE.ps1",
        "System bat files"
    )

    foreach ($item in $rootItems) {
        Copy-RequiredItem $item
    }

    New-PortableDirectory "Input"
    New-PortableDirectory "Output"
    New-PortableDirectory "Listener Folder"
    New-PortableDirectory "Core"

    $coreItems = @(
        "Core\bootstrap.bat",
        "Core\console_env.bat",
        "Core\run_console.bat",
        "Core\gpu_smoke_test.py",
        "Core\install_ffmpeg.ps1",
        "Core\install_uv.ps1",
        "Core\portable_env.bat",
        "Core\requirements.txt",
        "Core\requirements_runtime_no_torch.txt",
        "Core\run_step.ps1",
        "Core\wisperx_luterforge.py",
        "Core\wx_live_runner.py",
        "Core\agent_mcp.py",
        "Core\agent_worker.py",
        "Core\requirements_mcp.txt"
    )

    foreach ($item in $coreItems) {
        Copy-RequiredItem $item
    }
    if (Test-Path -LiteralPath (Join-Path $ProjectRoot "Core\bin") -PathType Container) {
        Copy-RequiredItem "Core\bin"
    }

    $excluded = @(
        "Core\.venv",
        "Core\.mcp-venv",
        "Core\install-mode.txt",
        "Core\Python",
        "Core\cache",
        "Core\tools",
        "Core\__pycache__",
        "Core\bootstrap.log",
        "Core\last_start_output.log",
        ".codegraph",
        "config.json",
        "data",
        "Input\*",
        "Output\*",
        "Listener Folder\*"
    )

    if ($env:WX_LANG -eq "ru") { Write-Host "[АРХИВ] Восстанавливаемые и создаваемые файлы вне архива:" } else { Write-Host "[PACK] Excluded self-restorable/generated content:" }
    foreach ($item in $excluded) {
        Write-Host "       - $item"
    }

    if (Test-Path -LiteralPath $OutputPath) {
        Remove-Item -LiteralPath $OutputPath -Force
    }

    $outputParent = Split-Path -Parent $OutputPath
    if (-not [string]::IsNullOrWhiteSpace($outputParent)) {
        New-Item -ItemType Directory -Force -Path $outputParent | Out-Null
    }

    Compress-Archive -LiteralPath $stageProject -DestinationPath $OutputPath -CompressionLevel Optimal -Force

    $archive = Get-Item -LiteralPath $OutputPath
    $sizeMb = [math]::Round($archive.Length / 1MB, 2)
    if ($env:WX_LANG -eq "ru") { Write-Host "[АРХИВ] Готово: $($archive.FullName)" } else { Write-Host "[PACK] Done: $($archive.FullName)" }
    if ($env:WX_LANG -eq "ru") { Write-Host "[АРХИВ] Размер: $sizeMb МБ" } else { Write-Host "[PACK] Size: $sizeMb MB" }
}
finally {
    if (Test-Path -LiteralPath $stageRoot) {
        Remove-Item -LiteralPath $stageRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
