param(
    [string]$OutputDirectory = 'build/windows',
    [version]$Version = '0.1.1.0'
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONPATH = Join-Path $PSScriptRoot 'english_ui'
$buildArgs = @(
    '-m', 'nuitka', '--mode=standalone', '--enable-plugin=pyqt5',
    '--assume-yes-for-downloads', '--windows-console-mode=disable',
    '--windows-icon-from-ico=assets/icons/campus-desk.ico',
    '--company-name=Campus Desk', '--product-name=Campus Desk',
    "--file-version=$Version", "--product-version=$Version",
    '--file-description=Campus Desk', '--output-filename=CampusDesk.exe',
    "--output-dir=$OutputDirectory", "--report=$OutputDirectory/compilation-report.xml",
    '--include-data-dir=assets=assets',
    '--include-data-files=notification/sources.json=notification/sources.json',
    '--include-data-files=english_ui/locale.en.json=locale.en.json',
    '--include-data-dir=english_ui/fixtures=fixtures',
    '--include-package=desktop_ui', '--include-package-data=qtawesome',
    '--include-package-data=fake_useragent', '--include-package-data=certifi',
    '--include-data-files=english_ui/desktop_ui/*.json=desktop_ui/',
    '--nofollow-import-to=unittest,test,pytest,tkinter', '--jobs=8',
    'CampusDesk.py'
)
& "$PSScriptRoot/.venv/Scripts/python.exe" @buildArgs
if ($LASTEXITCODE -ne 0) { throw "Nuitka build failed with exit code $LASTEXITCODE" }
