param(
    [string]$Board = "waveshare_esp32_s3_zero",
    [string]$BoardFile,
    [switch]$ValidateOnly,
    [switch]$Flash,
    [string]$Port,
    [switch]$AcknowledgeUnverifiedBoard
)

$ErrorActionPreference = "Stop"

function Get-RepoRoot {
    return (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

function Invoke-Python {
    param([string[]]$Arguments)
    & py -3 @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Python command failed with exit code $LASTEXITCODE"
    }
}

$repoRoot = Get-RepoRoot
$generator = Join-Path $repoRoot "tools\generate_board_config.py"
$firmwareRoot = Join-Path $repoRoot "firmware"

$queryArgs = @($generator)
if ($BoardFile) {
    $queryArgs += @("--manifest", (Resolve-Path $BoardFile).Path)
} else {
    $queryArgs += @("--board", $Board)
}

$boardId = (& py -3 @($queryArgs + @("--print-field", "board_id"))).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($boardId)) {
    throw "Failed to read board_id from board manifest."
}
$idfTarget = (& py -3 @($queryArgs + @("--print-field", "idf_target"))).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($idfTarget)) {
    throw "Failed to read idf_target from board manifest."
}
$knownGood = (& py -3 @($queryArgs + @("--print-field", "known_good"))).Trim()
if ($LASTEXITCODE -ne 0) {
    throw "Failed to read known_good from board manifest."
}
$requiresAck = (& py -3 @($queryArgs + @("--print-field", "requires_ack"))).Trim()
if ($LASTEXITCODE -ne 0) {
    throw "Failed to read requires_ack from board manifest."
}

$generatedDir = Join-Path $firmwareRoot "generated\$boardId"
$buildDir = Join-Path $firmwareRoot "build\$boardId"
$sdkconfigPath = Join-Path $buildDir "sdkconfig"
$generatedDirCmake = "generated/$boardId"
$sdkconfigPathCmake = "build/$boardId/sdkconfig"

$generateArgs = @($generator)
if ($BoardFile) {
    $generateArgs += @("--manifest", (Resolve-Path $BoardFile).Path)
} else {
    $generateArgs += @("--board", $Board)
}
$generateArgs += @("--output-dir", $generatedDir)
if ($ValidateOnly) {
    $generateArgs += "--validate-only"
}
Invoke-Python -Arguments $generateArgs

if ($knownGood -ne "true") {
    Write-Warning "UNVERIFIED BOARD MANIFEST: $boardId. Complete hardware acceptance before marking known_good=true."
}
if ($requiresAck -eq "true" -and $Flash -and -not $AcknowledgeUnverifiedBoard) {
    throw "Board manifest requires explicit acknowledgement. Re-run with -AcknowledgeUnverifiedBoard to flash."
}
if ($ValidateOnly) {
    exit 0
}

$sdkconfigDefaults = "sdkconfig.defaults;generated/$boardId/sdkconfig.board.defaults"
$env:SDKCONFIG_DEFAULTS = $sdkconfigDefaults
$env:BOARD_GENERATED_DIR = $generatedDir

Push-Location $firmwareRoot
try {
    Write-Host "Board: $boardId"
    Write-Host "IDF target: $idfTarget"
    Write-Host "Generated dir: $generatedDir"
    Write-Host "Build dir: $buildDir"
    Write-Host "SDKCONFIG: $sdkconfigPath"
    Write-Host "SDKCONFIG_DEFAULTS: $sdkconfigDefaults"
    idf.py -B "build/$boardId" "-DBOARD_GENERATED_DIR=$generatedDirCmake" "-DSDKCONFIG=$sdkconfigPathCmake" set-target $idfTarget
    if ($LASTEXITCODE -ne 0) {
        throw "idf.py set-target failed with exit code $LASTEXITCODE"
    }
    idf.py -B "build/$boardId" "-DBOARD_GENERATED_DIR=$generatedDirCmake" "-DSDKCONFIG=$sdkconfigPathCmake" build
    if ($LASTEXITCODE -ne 0) {
        throw "idf.py build failed with exit code $LASTEXITCODE"
    }
    if ($Flash) {
        $flashArgs = @("-B", "build/$boardId", "-DBOARD_GENERATED_DIR=$generatedDirCmake", "-DSDKCONFIG=$sdkconfigPathCmake")
        if ($Port) {
            $flashArgs += @("-p", $Port)
        }
        $flashArgs += "flash"
        idf.py @flashArgs
        if ($LASTEXITCODE -ne 0) {
            throw "idf.py flash failed with exit code $LASTEXITCODE"
        }
    }
} finally {
    Pop-Location
}
