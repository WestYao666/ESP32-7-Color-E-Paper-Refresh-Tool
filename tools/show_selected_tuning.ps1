param(
    [Alias("Host")]
    [string]$DeviceHost = "192.168.31.243",
    [string]$SelectedDir,
    [int]$WaitTimeout = 300,
    [int]$StartIndex = 1,
    [string]$HistoryPath,
    [switch]$OpenPreview,
    [switch]$DryRun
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

function Resolve-ProjectPath {
    param([string]$PathText)

    if ([System.IO.Path]::IsPathRooted($PathText)) {
        return (Resolve-Path -LiteralPath $PathText).Path
    }
    return (Resolve-Path -LiteralPath (Join-Path (Get-RepoRoot) $PathText)).Path
}

function Get-ShortFileHash {
    param([string]$Path)

    return (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash.Substring(0, 12)
}

$repoRoot = Get-RepoRoot
if ([string]::IsNullOrWhiteSpace($SelectedDir)) {
    $SelectedDir = Join-Path $repoRoot "out\photo_2025-11-23_11-32-34_tuning\selected"
}
$SelectedDir = (Resolve-Path -LiteralPath $SelectedDir).Path
$selectedCsv = Join-Path $SelectedDir "selected.csv"
if (-not (Test-Path $selectedCsv)) {
    throw "selected.csv not found: $selectedCsv"
}
if ([string]::IsNullOrWhiteSpace($HistoryPath)) {
    $HistoryPath = Join-Path $SelectedDir "show_history.csv"
}

$items = Import-Csv -Path $selectedCsv |
    Sort-Object @{ Expression = { [int]$_.rank }; Ascending = $true }, @{ Expression = { $_.dither }; Ascending = $true } |
    ForEach-Object {
        $bmpPath = Resolve-ProjectPath $_.bmp
        $previewPath = Resolve-ProjectPath $_.preview
        [pscustomobject]@{
            Rank = [int]$_.rank
            Score = $_.score
            Fit = $_.fit
            Dither = $_.dither
            Brightness = $_.brightness
            Contrast = $_.contrast
            Saturation = $_.saturation
            Gamma = $_.gamma
            Bmp = $bmpPath
            Preview = $previewPath
        }
    }

if ($items.Count -eq 0) {
    throw "No selected BMP entries found in $selectedCsv"
}
if ($StartIndex -lt 1 -or $StartIndex -gt $items.Count) {
    throw "-StartIndex must be between 1 and $($items.Count)."
}

Write-Host "Selected tuning set: $SelectedDir"
Write-Host "Device host: $DeviceHost"
Write-Host "Images: $($items.Count)"
Write-Host "Wait timeout: $WaitTimeout seconds"
Write-Host "History: $HistoryPath"
Write-Host ""
Write-Host "Order:"
for ($i = 0; $i -lt $items.Count; $i++) {
    $item = $items[$i]
    $name = Split-Path -Leaf $item.Bmp
    $shortHash = Get-ShortFileHash -Path $item.Bmp
    Write-Host ("  {0,2}. rank={1,3} score={2,7} hash={3} fit={4,-7} dither={5,-18} b={6} c={7} s={8} g={9} {10}" -f ($i + 1), $item.Rank, $item.Score, $shortHash, $item.Fit, $item.Dither, $item.Brightness, $item.Contrast, $item.Saturation, $item.Gamma, $name)
}

if ($DryRun) {
    Write-Host ""
    Write-Host "DryRun: no image will be sent. Runtime send uses: send <bmp> --fit stretch --dither none --rotate 0 --no-save-preview"
    exit 0
}

$token = Get-EpaperToken
$index = $StartIndex - 1

Write-Host ""
Write-Host "Press Enter to refresh the next image. Type q then Enter to quit."
Write-Host "The token is loaded but will not be printed."
if ($OpenPreview) {
    Write-Host "Preview images will be opened before each send."
}

if (-not (Test-Path $HistoryPath)) {
    "time,index,rank,score,hash,fit,dither,brightness,contrast,saturation,gamma,exit_code,bmp,preview" | Set-Content -Encoding UTF8 -Path $HistoryPath
}

while ($true) {
    $item = $items[$index]
    $shortHash = Get-ShortFileHash -Path $item.Bmp
    $label = "#{0}/{1} rank={2} score={3} hash={4} fit={5} dither={6} b={7} c={8} s={9} g={10}" -f ($index + 1), $items.Count, $item.Rank, $item.Score, $shortHash, $item.Fit, $item.Dither, $item.Brightness, $item.Contrast, $item.Saturation, $item.Gamma
    $inputText = Read-Host "$label"
    if ($inputText -match '^\s*q\s*$') {
        Write-Host "Stopped."
        break
    }

    Write-Host "Sending: $(Split-Path -Leaf $item.Bmp)"
    Write-Host "Preview: $($item.Preview)"
    if ($OpenPreview) {
        Start-Process -FilePath $item.Preview | Out-Null
    }
    $exitCode = Invoke-EpaperCtl -Arguments @(
        "send",
        $item.Bmp,
        "--host",
        $DeviceHost,
        "--token",
        $token,
        "--fit",
        "stretch",
        "--dither",
        "none",
        "--rotate",
        "0",
        "--no-save-preview",
        "--wait-timeout",
        [string]$WaitTimeout
    )
    $historyLine = '"{0}",{1},{2},"{3}","{4}","{5}","{6}","{7}","{8}","{9}","{10}",{11},"{12}","{13}"' -f (Get-Date -Format o), ($index + 1), $item.Rank, $item.Score, $shortHash, $item.Fit, $item.Dither, $item.Brightness, $item.Contrast, $item.Saturation, $item.Gamma, $exitCode, $item.Bmp.Replace('"', '""'), $item.Preview.Replace('"', '""')
    Add-Content -Encoding UTF8 -Path $HistoryPath -Value $historyLine
    if ($exitCode -ne 0) {
        Write-Host "Send failed with exit code $exitCode. The script will stay on the same image so you can retry it; press q to quit."
        continue
    }

    Write-Host "Done. Advancing to next image."
    $index = ($index + 1) % $items.Count
}
