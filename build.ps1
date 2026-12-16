# Builds the finished Windows app:  .\build.ps1
#   1. dist\MyPlanner.exe                      (PyInstaller)
#   2. installer_output\MyPlanner-Setup-*.exe  (Inno Setup, if installed)
#   3. copies the installer into website\downloads\ ready to upload
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

foreach ($f in "firebase_config.json", "credentials.json") {
    if (-not (Test-Path $f)) { Write-Warning "$f is missing - Google sign-in will NOT work in this build (see README.md)." }
}

python -m pip install --quiet -r requirements.txt
python -m PyInstaller --noconfirm --clean MyPlanner.spec
if (-not (Test-Path "dist\MyPlanner.exe")) { throw "PyInstaller did not produce dist\MyPlanner.exe" }
Write-Host "Built dist\MyPlanner.exe"

$iscc = @(
    "$env:ProgramFiles\Inno Setup 7\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($iscc) {
    & $iscc "installer\MyPlanner.iss"
    New-Item -ItemType Directory -Force website\downloads | Out-Null
    Copy-Item installer_output\MyPlanner-Setup-*.exe website\downloads\ -Force
    Write-Host "Installer ready in installer_output\ and copied to website\downloads\"
} else {
    Write-Warning "Inno Setup not found - install it from https://jrsoftware.org/isdl.php to make the installer. dist\MyPlanner.exe still works on its own."
}
