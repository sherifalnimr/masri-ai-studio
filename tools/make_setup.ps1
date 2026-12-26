# Builds Masri-AI-Studio-Setup.exe from the committed files. Needs Windows, git and Inno Setup 6.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
Remove-Item stage -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory stage | Out-Null
git archive -o stage.tar HEAD app.py masri requirements.txt requirements-windows.lock LICENSE NOTICE.md README.md
& "$env:SystemRoot\System32\tar.exe" -xf stage.tar -C stage
if ($LASTEXITCODE -ne 0) { throw 'Could not unpack the files.' }
$inno = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $inno) { throw 'Inno Setup 6 was not found.' }
& $inno /Q assets-windows\setup.iss
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup failed.' }
Remove-Item stage, stage.tar -Recurse -Force
Write-Host 'Built Masri-AI-Studio-Setup.exe'
