# Finishes the installation: Python, the libraries and the voices. Started by the setup program.
# Everything goes in this folder. Projects, voices and videos are never touched. Safe to run again.
param([switch]$SkipVoice)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
# A newer PowerShell can leave its own module folders behind, which this version cannot use.
$env:PSModulePath = "$env:ProgramFiles\WindowsPowerShell\Modules;$env:SystemRoot\System32\WindowsPowerShell\v1.0\Modules"
$Program = $PSScriptRoot
try { Start-Transcript -LiteralPath (Join-Path $Program 'install-log.txt') -Force | Out-Null } catch { }
$UvUrl = 'https://files.pythonhosted.org/packages/bf/58/06a44d31faa6c149eb8ff52b5f8788a1a7ab49a99600d648c49c96d0f53d/uv-0.14.0-py3-none-win_amd64.whl'
$UvSha = 'bf2aa77b0798ddc74520593c4a89f37deca603761eec08a792587a934f42ecb3'
$Work = Join-Path $Program 'download'

function Step($text) { Write-Host ''; Write-Host "== $text" }
function Check($text) { if ($LASTEXITCODE -ne 0) { throw $text } }

try {
    $host.UI.RawUI.WindowTitle = 'Installing Masri AI Studio'
    Write-Host 'Installing Masri AI Studio. Please keep this window open. It closes by itself.'
    $Ready = Join-Path $Program 'ready'
    $Python = Join-Path $Program 'env\Scripts\python.exe'
    $Uv = Join-Path $Program 'uv.exe'
    if (-not (Test-Path -LiteralPath $Ready)) {
        $free = [math]::Floor((New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($Program))).AvailableFreeSpace / 1GB)
        if ($free -lt 8) { throw "8 GB of free disk space is needed. You have $free GB." }
    }
    New-Item -ItemType Directory -Force $Work | Out-Null

    Step '1 of 3: preparing Python (kept separate from any Python you have)'
    $env:UV_CACHE_DIR = Join-Path $Work 'cache'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $Program 'python'
    $env:UV_PYTHON_INSTALL_REGISTRY = '0'
    $env:UV_PYTHON_INSTALL_BIN = '0'
    $env:UV_NO_CONFIG = '1'
    $env:PYTHONUTF8 = '1'
    if (-not (Test-Path -LiteralPath $Uv)) {
        $zip = Join-Path $Work 'uv.zip'
        & curl.exe -fL --retry 3 -o $zip $UvUrl
        Check 'The download failed. Check the internet connection.'
        if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $UvSha) { throw 'The Python installer was damaged. Try again.' }
        Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $Work 'uv') -Force
        Copy-Item -LiteralPath (Join-Path $Work 'uv\uv-0.14.0.data\scripts\uv.exe') -Destination $Uv
    }
    if (-not (Test-Path -LiteralPath $Python)) {
        & $Uv venv --quiet --clear --python 3.11 --managed-python (Join-Path $Program 'env')
        Check 'Python could not be installed.'
    }

    Step '2 of 3: installing the libraries'
    & $Uv pip sync --python $Python --require-hashes --only-binary :all: (Join-Path $Program 'app\requirements-windows.lock')
    Check 'The libraries could not be installed. If the app is open, close it, then run the setup again.'
    # Microsoft's runtime files sit beside Python, so nothing extra has to be installed on the PC.
    $base = (& $Python -c 'import sys; print(sys.base_prefix)')
    Copy-Item -Path (Join-Path $Program 'env\Scripts\msvcp140*.dll'), (Join-Path $Program 'env\Scripts\vcruntime140*.dll'), (Join-Path $Program 'env\Scripts\concrt140.dll') -Destination $base -Force

    if (-not $SkipVoice) {
        Step '3 of 3: downloading the Egyptian voices (about 3.2 GB, only once)'
        Push-Location -LiteralPath (Join-Path $Program 'app')
        $env:HF_HUB_DISABLE_TELEMETRY = '1'
        $env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
        & $Python -m masri.voice.download
        $code = $LASTEXITCODE
        Pop-Location
        if ($code -ne 0) { throw 'The voices could not be downloaded. Run the setup again to continue from here.' }
    }
    Remove-Item -LiteralPath $Work -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType File -Force $Ready | Out-Null
    Write-Host ''
    Write-Host 'Done.'
    exit 0
} catch {
    Write-Host ''
    Write-Host "Stopped: $($_.Exception.Message)" -ForegroundColor Red
    if (-not $env:CI) { Read-Host 'Press Enter to close' }
    exit 1
}
