param([switch]$CreateDesktopShortcut)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$scratch = Join-Path $env:LOCALAPPDATA 'HOI4CheatManager-build'
$venv = Join-Path $scratch 'venv'
$python = Join-Path $venv 'Scripts/python.exe'
$delivery = Join-Path $root 'deliverables/cheat-manager/app'
$name = 'HOI4 Cheat Manager'

if (!(Test-Path -LiteralPath $python)) {
    & python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'Failed to create the build environment.' }
}
& $python -m pip install 'pyinstaller==6.22.3' 'pillow==13.0.0' 'opencv-python-headless==5.1.0.95' 'numpy==2.5.5'
if ($LASTEXITCODE -ne 0) { throw 'Failed to install build dependencies.' }

Push-Location -LiteralPath $root
try {
    $asset = '{0}:cheat_manager' -f (Join-Path $PSScriptRoot 'ocr.ps1')
    $icons = Join-Path $PSScriptRoot 'assets'
    $iconData = '{0}:cheat_manager/assets' -f (Join-Path $icons '*.ico')
    $options = @('--noconfirm', '--onedir', '--windowed', '--noupx', '--name', $name, '--paths', $root,
        '--distpath', $delivery, '--workpath', (Join-Path $scratch 'work'), '--specpath', $scratch,
        '--icon', (Join-Path $icons 'Default.ico'), '--add-data', $iconData,
        '--add-data', $asset, (Join-Path $PSScriptRoot '__main__.py'))
    & $python -m PyInstaller @options
    if ($LASTEXITCODE -ne 0) { throw 'The Windows application build failed.' }
}
finally {
    Pop-Location
}

$app = Join-Path $delivery "$name/$name.exe"
if (!(Test-Path -LiteralPath $app)) { throw 'The application launcher was not created.' }
if ($CreateDesktopShortcut) {
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $shell = New-Object -ComObject WScript.Shell
    $path = Join-Path $desktop "$name.lnk"
    $shortcut = $shell.CreateShortcut($path)
    if ($shortcut.TargetPath -and $shortcut.TargetPath -ne $app) {
        $path = Join-Path $desktop "$name (World Builder).lnk"
        $shortcut = $shell.CreateShortcut($path)
        if ($shortcut.TargetPath -and $shortcut.TargetPath -ne $app) {
            throw "The existing shortcut points to another application: $path"
        }
    }
    $shortcut.TargetPath = $app
    $shortcut.WorkingDirectory = Split-Path -Parent $app
    $shortcut.IconLocation = "$app,0"
    $shortcut.Description = 'HOI4 World Builder cheat manager'
    $shortcut.Save()
    Get-Item -LiteralPath $path | Select-Object FullName
}
Get-Item -LiteralPath $app | Select-Object FullName, Length
