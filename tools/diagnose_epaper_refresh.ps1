param(
    [string]$Port = "COM3",
    [Alias("Host")]
    [string]$DeviceHost = "192.168.31.243",
    [string]$Board = "waveshare_esp32_s3_zero",
    [string]$BoardFile,
    [int]$DurationSeconds = 240,
    [int]$BaudRate = 115200,
    [switch]$NoTrigger
)

$ErrorActionPreference = "Stop"

function Get-RepoRoot {
    return (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

function Get-EpaperToken {
    if ($env:EPAPER_AUTH_TOKEN) {
        return $env:EPAPER_AUTH_TOKEN
    }

    $repoRoot = Get-RepoRoot
    $secretsPath = Join-Path $repoRoot "firmware\main\secrets.h"
    if (-not (Test-Path $secretsPath)) {
        throw "Token not found. Set EPAPER_AUTH_TOKEN or create firmware\main\secrets.h."
    }

    $content = Get-Content -Raw -Path $secretsPath
    $match = [regex]::Match($content, '(?m)^\s*#define\s+EPAPER_AUTH_TOKEN\s+"((?:\\.|[^"\\])*)"')
    if (-not $match.Success) {
        throw "EPAPER_AUTH_TOKEN was not found in firmware\main\secrets.h."
    }

    return ($match.Groups[1].Value -replace '\\"','"' -replace '\\\\','\')
}

function Get-BoardManifest {
    $repoRoot = Get-RepoRoot
    $generator = Join-Path $repoRoot "tools\generate_board_config.py"
    $args = @($generator)
    if ($BoardFile) {
        $args += @("--manifest", (Resolve-Path $BoardFile).Path)
    } else {
        $args += @("--board", $Board)
    }

    $boardId = (& py -3 @($args + @("--print-field", "board_id"))).Trim()
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($boardId)) {
        throw "Failed to read board manifest for diagnostics."
    }
    $generatedDir = Join-Path $repoRoot "firmware\generated\$boardId"
    & py -3 @($args + @("--output-dir", $generatedDir)) | Out-Host
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to generate normalized board manifest."
    }
    $normalized = Join-Path $generatedDir "board_manifest.normalized.json"
    return (Get-Content -Raw -Path $normalized | ConvertFrom-Json)
}

function Invoke-EpaperCtl {
    param([string[]]$Arguments)

    $repoRoot = Get-RepoRoot
    $cliRoot = Join-Path $repoRoot "cli"
    $oldPythonPath = $env:PYTHONPATH
    try {
        if ([string]::IsNullOrWhiteSpace($oldPythonPath)) {
            $env:PYTHONPATH = $cliRoot
        } else {
            $env:PYTHONPATH = "$cliRoot;$oldPythonPath"
        }
        $output = & py -3 -m epaperctl.cli @Arguments 2>&1
        $exitCode = $LASTEXITCODE
        if ($output) {
            $output | ForEach-Object { Write-Host $_ }
        }
        return [int]$exitCode
    } finally {
        $env:PYTHONPATH = $oldPythonPath
    }
}

function Invoke-EpaperCtlText {
    param([string[]]$Arguments)

    $repoRoot = Get-RepoRoot
    $cliRoot = Join-Path $repoRoot "cli"
    $oldPythonPath = $env:PYTHONPATH
    try {
        if ([string]::IsNullOrWhiteSpace($oldPythonPath)) {
            $env:PYTHONPATH = $cliRoot
        } else {
            $env:PYTHONPATH = "$cliRoot;$oldPythonPath"
        }
        return ((& py -3 -m epaperctl.cli @Arguments 2>&1) -join "`n")
    } finally {
        $env:PYTHONPATH = $oldPythonPath
    }
}

function Test-LogPattern {
    param(
        [string]$Path,
        [string]$Pattern
    )

    if (-not (Test-Path $Path)) {
        return $false
    }
    return [bool](Select-String -Path $Path -Pattern $Pattern -CaseSensitive:$false -Quiet)
}

function Start-SerialCaptureJob {
    param(
        [string]$SerialPortName,
        [int]$SerialBaudRate,
        [int]$Seconds,
        [string]$OutputPath
    )

    Start-Job -ArgumentList $SerialPortName, $SerialBaudRate, $Seconds, $OutputPath -ScriptBlock {
        param($SerialPortName, $SerialBaudRate, $Seconds, $OutputPath)

        $ErrorActionPreference = "Stop"
        $serial = $null
        $deadline = [DateTime]::UtcNow.AddSeconds($Seconds)
        try {
            $serial = [System.IO.Ports.SerialPort]::new($SerialPortName, $SerialBaudRate, [System.IO.Ports.Parity]::None, 8, [System.IO.Ports.StopBits]::One)
            $serial.ReadTimeout = 200
            $serial.Open()
            Add-Content -Path $OutputPath -Value "[diagnose] serial capture started port=$SerialPortName baud=$SerialBaudRate utc=$([DateTime]::UtcNow.ToString('o'))"

            while ([DateTime]::UtcNow -lt $deadline) {
                try {
                    $data = $serial.ReadExisting()
                    if (-not [string]::IsNullOrEmpty($data)) {
                        Add-Content -Path $OutputPath -Value $data
                    }
                } catch [TimeoutException] {
                }
                Start-Sleep -Milliseconds 100
            }
        } catch {
            Add-Content -Path $OutputPath -Value "[diagnose] serial capture failed: $($_.Exception.Message)"
        } finally {
            if ($serial -and $serial.IsOpen) {
                $serial.Close()
            }
            Add-Content -Path $OutputPath -Value "[diagnose] serial capture stopped utc=$([DateTime]::UtcNow.ToString('o'))"
        }
    }
}

if ($DurationSeconds -lt 20) {
    throw "-DurationSeconds must be at least 20."
}

if ($NoTrigger) {
    $manifest = Get-BoardManifest
    Write-Host "NoTrigger plan:"
    Write-Host "  Board: $($manifest.board_id)"
    Write-Host "  Serial port: $Port"
    Write-Host "  Device host: $DeviceHost"
    Write-Host "  Duration seconds: $DurationSeconds"
    Write-Host "  Baud rate: $BaudRate"
    Write-Host "  Would capture serial log, load token without printing it, trigger test-pattern, poll status, and summarize board hardware acceptance signals."
    exit 0
}

$manifest = Get-BoardManifest
$token = Get-EpaperToken
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$logPath = Join-Path $env:TEMP "epaper-refresh-$timestamp.log"
New-Item -ItemType File -Path $logPath -Force | Out-Null
$lastStatusText = ""

Write-Host "Serial log: $logPath"
Write-Host "Board manifest: $($manifest.board_id) target=$($manifest.idf_target) display=$($manifest.display.id)"
Write-Host "Expected pins: MOSI=$($manifest.pins.mosi) SCK=$($manifest.pins.sck) CS=$($manifest.pins.cs) DC=$($manifest.pins.dc) RST=$($manifest.pins.rst) BUSY=$($manifest.pins.busy)"
Write-Host "Starting serial capture on $Port at $BaudRate baud for $DurationSeconds seconds."
$job = Start-SerialCaptureJob -SerialPortName $Port -SerialBaudRate $BaudRate -Seconds $DurationSeconds -OutputPath $logPath

try {
    Start-Sleep -Seconds 2

    Write-Host "Triggering test-pattern on $DeviceHost. Token is loaded but will not be printed."
    $triggerExit = Invoke-EpaperCtl -Arguments @("test-pattern", "--host", $DeviceHost, "--token", $token)
    Write-Host "test-pattern exit code: $triggerExit"

    $deadline = (Get-Date).AddSeconds($DurationSeconds)
    do {
        Start-Sleep -Seconds 2
        $statusText = Invoke-EpaperCtlText -Arguments @("status", "--host", $DeviceHost)
        $lastStatusText = $statusText
        Write-Host $statusText
        if ($statusText -match '"state"\s*:\s*"(done|error|idle)"') {
            break
        }
    } while ((Get-Date) -lt $deadline)
} finally {
    $remaining = [Math]::Max(0, [int]($job.PSBeginTime.AddSeconds($DurationSeconds) - (Get-Date)).TotalSeconds)
    if ($remaining -gt 0) {
        Start-Sleep -Seconds ([Math]::Min($remaining, 5))
    }
    Stop-Job -Job $job -ErrorAction SilentlyContinue | Out-Null
    Receive-Job -Job $job -ErrorAction SilentlyContinue | Out-Null
    Remove-Job -Job $job -Force -ErrorAction SilentlyContinue
}

Write-Host ""
Write-Host "Serial log saved to: $logPath"
Write-Host "Key lines:"
$patterns = "SPI ready|GPIO self-test|RST=|pin levels|BUSY wait|display refresh sequence|test pattern|failed|timeout"
$matches = Select-String -Path $logPath -Pattern $patterns -CaseSensitive:$false
if ($matches) {
    $matches | ForEach-Object { Write-Host $_.Line }
} else {
    Write-Host "(no key lines matched)"
}

Write-Host ""
Write-Host "Acceptance summary:"
$expectedLog = [regex]::Escape($manifest.diagnostics.expected_spi_log)
$expectedPinsSeen = Test-LogPattern -Path $logPath -Pattern $expectedLog
$refreshStarted = Test-LogPattern -Path $logPath -Pattern "display refresh sequence start"
$refreshDone = Test-LogPattern -Path $logPath -Pattern "display refresh sequence done"
$busyActive = Test-LogPattern -Path $logPath -Pattern "BUSY became active stage=display-refresh"
$busyNoActivity = Test-LogPattern -Path $logPath -Pattern "BUSY did not become active stage=display-refresh"
$refreshFailed = Test-LogPattern -Path $logPath -Pattern "epaper_refresh_failed|test pattern failed|refresh busy activity/timeout failed"
$statusDone = $lastStatusText -match '"state"\s*:\s*"done"'
$statusError = $lastStatusText -match '"state"\s*:\s*"error"'

Write-Host "  Expected board pin log seen: $expectedPinsSeen"
Write-Host "  Refresh sequence started: $refreshStarted"
Write-Host "  Refresh sequence done: $refreshDone"
Write-Host "  BUSY activity seen: $busyActive"
Write-Host "  BUSY no-activity failure seen: $busyNoActivity"
Write-Host "  Final HTTP status done: $statusDone"
Write-Host "  Final HTTP status error: $statusError"

if ($statusDone -and ($refreshDone -or $busyActive)) {
    Write-Host "  Result: protocol/log path passed. Visually confirm the panel refreshed and displayed the test pattern."
} elseif ($statusError -or $busyNoActivity -or $refreshFailed) {
    Write-Host "  Result: hardware refresh failed. Check VCC=$($manifest.wiring.vcc), GND=$($manifest.wiring.gnd), DIN=GPIO$($manifest.pins.mosi), CLK=GPIO$($manifest.pins.sck), CS=GPIO$($manifest.pins.cs), DC=GPIO$($manifest.pins.dc), RST=GPIO$($manifest.pins.rst), BUSY=GPIO$($manifest.pins.busy), HAT switch, and FPC cable."
} else {
    Write-Host "  Result: inconclusive. Check the full serial log and rerun with the selected board connected on the selected COM port."
}
