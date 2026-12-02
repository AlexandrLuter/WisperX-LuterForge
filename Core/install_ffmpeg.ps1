$ErrorActionPreference = 'Stop'

$bin = Join-Path $PSScriptRoot 'bin'
$executables = 'ffmpeg.exe', 'ffprobe.exe'
$libraries = 'avcodec-61.dll', 'avdevice-61.dll', 'avfilter-10.dll', 'avformat-61.dll', 'avutil-59.dll', 'postproc-58.dll', 'swresample-5.dll', 'swscale-8.dll'
$missing = @(($libraries + $executables + 'ffmpeg-LICENSE.txt') | Where-Object {
    -not (Test-Path -LiteralPath (Join-Path $bin $_) -PathType Leaf)
})
if ($missing.Count -eq 0) { exit 0 }

$url = 'https://github.com/GyanD/codexffmpeg/releases/download/7.1.1/ffmpeg-7.1.1-full_build-shared.zip'
$sha256 = '9f28727e8b472a04c1d2e520aaa425dca82721b995139b35710091130ea6e699'
$work = Join-Path ([System.IO.Path]::GetTempPath()) ("wisperx-luterforge-ffmpeg-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null

try {
    $archive = Join-Path $work 'ffmpeg.zip'
    if ($env:WX_LANG -eq "ru") { Write-Host '[НАСТРОЙКА] Загрузка FFmpeg, FFprobe и библиотек TorchCodec...' } else { Write-Host '[SETUP] Downloading FFmpeg, FFprobe and shared libraries for TorchCodec...' }
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (Test-Path -LiteralPath $curl -PathType Leaf) {
        & $curl --fail --location --retry 2 --connect-timeout 30 --max-time 1800 --silent --show-error --output $archive $url
        if ($LASTEXITCODE -ne 0) { throw "FFmpeg download failed (curl exit code $LASTEXITCODE)." }
    }
    else {
        $ProgressPreference = 'SilentlyContinue'
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $archive -TimeoutSec 1800
    }
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $sha256) {
        throw 'The FFmpeg archive failed SHA-256 verification.'
    }

    Expand-Archive -LiteralPath $archive -DestinationPath $work
    $source = Join-Path $work 'ffmpeg-7.1.1-full_build-shared\bin'
    Copy-Item -LiteralPath (Join-Path $source '..\LICENSE') -Destination (Join-Path $source 'ffmpeg-LICENSE.txt')
    foreach ($name in $executables) {
        & (Join-Path $source $name) -version | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "The downloaded $name failed to start." }
    }

    New-Item -ItemType Directory -Force -Path $bin | Out-Null
    foreach ($name in $missing) {
        $destination = Join-Path $bin $name
        if (Test-Path -LiteralPath $destination -PathType Leaf) { continue }
        $staged = Join-Path $bin ("$name." + [guid]::NewGuid().ToString('N') + '.tmp')
        try {
            Copy-Item -LiteralPath (Join-Path $source $name) -Destination $staged
            try {
                [System.IO.File]::Move($staged, $destination)
            }
            catch {
                if (-not (Test-Path -LiteralPath $destination -PathType Leaf)) { throw }
            }
        }
        finally {
            Remove-Item -LiteralPath $staged -Force -ErrorAction SilentlyContinue
        }
    }
}
finally {
    Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
}
