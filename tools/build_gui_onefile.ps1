param(
    [string]$Name = "epaper-gui",
    [switch]$Clean
)

$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$cliRoot = Join-Path $repoRoot "cli"

if ($Clean) {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $repoRoot "build")
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $repoRoot "dist")
}

Push-Location $cliRoot
try {
    py -3 -m pip install -e ".[gui]"
    py -3 -m PyInstaller `
        --onefile `
        --windowed `
        --name $Name `
        --collect-all PySide6 `
        --collect-submodules epaperctl `
        --add-data "$repoRoot\tools\generate_epaper_tuning_matrix.py;tools" `
        --distpath (Join-Path $repoRoot "dist") `
        --workpath (Join-Path $repoRoot "build\pyinstaller") `
        --specpath (Join-Path $repoRoot "build\pyinstaller") `
        (Join-Path $repoRoot "tools\run_gui.py")
} finally {
    Pop-Location
}

Write-Host "Built: $(Join-Path $repoRoot "dist\$Name.exe")"
