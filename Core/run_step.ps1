param(
    [Parameter(Mandatory = $true)]
    [string]$Title,

    [Parameter(Mandatory = $true)]
    [string]$LogPath,

    [string]$CommandLine,

    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Command
)

$ErrorActionPreference = "Stop"
$russian = $env:WX_LANG -eq "ru"
$verboseOutput = $env:WX_VERBOSE -eq "1"

if ($Command.Count -gt 0 -and $Command[0] -eq "--") {
    $Command = $Command[1..($Command.Count - 1)]
}

if ([string]::IsNullOrWhiteSpace($CommandLine)) {
    $CommandLine = $env:RUN_COMMAND
}

if (-not [string]::IsNullOrWhiteSpace($CommandLine)) {
    $exe = "cmd.exe"
    $arguments = @("/d", "/s", "/c", "$CommandLine 2>&1")
}
elseif ($Command.Count -ge 1) {
    $exe = $Command[0]
    $arguments = @()
    if ($Command.Count -gt 1) {
        $arguments = $Command[1..($Command.Count - 1)]
    }
}
else {
    if ($russian) { Write-Host "[ОШИБКА] Команда для этапа отсутствует: $Title" }
    else { Write-Host "[ERROR] No command provided for step: $Title" }
    exit 64
}

function Write-BootstrapLine {
    param([string]$Message)
    Write-Host $Message
    Add-Content -LiteralPath $LogPath -Value $Message -Encoding UTF8
}

$started = Get-Date
$sw = [System.Diagnostics.Stopwatch]::StartNew()

Write-BootstrapLine ""
if ($russian) { Write-BootstrapLine "[НАСТРОЙКА] $Title" }
else { Write-BootstrapLine "[SETUP] $Title" }
$timestamp = $started.ToString('yyyy-MM-dd HH:mm:ss')
$startMessage = if ($russian) { "Начало: $timestamp" } else { "Started: $timestamp" }
Add-Content -LiteralPath $LogPath -Value $startMessage -Encoding UTF8
if ($verboseOutput) { Write-Host $startMessage }
if (-not [string]::IsNullOrWhiteSpace($CommandLine)) {
    Add-Content -LiteralPath $LogPath -Value "[BOOTSTRAP] Command: $CommandLine" -Encoding UTF8
}

try {
    & $exe @arguments | ForEach-Object {
        $line = $_.ToString()
        Write-Host $line
        Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
    }
    $code = if ($null -ne $global:LASTEXITCODE) { [int]$global:LASTEXITCODE } else { 0 }
}
catch {
    $code = 1
    Add-Content -LiteralPath $LogPath -Value $_.Exception.Message -Encoding UTF8
    if ($verboseOutput) { Write-Host $_.Exception.Message }
}

$sw.Stop()
$elapsed = [Math]::Round($sw.Elapsed.TotalSeconds, 1)
if ($code -eq 0) {
    if ($russian) { Write-BootstrapLine "Завершено за $elapsed с" }
    else { Write-BootstrapLine "Completed in $elapsed s" }
}
else {
    if ($russian) { Write-BootstrapLine "[ОШИБКА] Код завершения $code, прошло $elapsed с" }
    else { Write-BootstrapLine "[ERROR] Step failed with exit code $code after $elapsed s" }
}

exit $code
