$ErrorActionPreference = "Stop"

$rootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $rootDir "back_end"
$frontendDir = Join-Path $rootDir "front_end"

if ($env:POLYGUARD_VENV) {
    if ([System.IO.Path]::IsPathRooted($env:POLYGUARD_VENV)) {
        $venvDir = $env:POLYGUARD_VENV
    } else {
        $venvDir = Join-Path $rootDir $env:POLYGUARD_VENV
    }
} else {
    $venvDir = Join-Path $rootDir ".venv"
}

$venvPython = Join-Path $venvDir "Scripts\python.exe"
$pythonLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
$pythonPrefix = @("-3")

if (-not $pythonLauncher) {
    $pythonLauncher = Get-Command python.exe -ErrorAction SilentlyContinue
    $pythonPrefix = @()
}

if (-not $pythonLauncher) {
    throw "Python 3 is required. Install Python and make sure 'py' or 'python' is on PATH."
}

if (-not (Test-Path $venvPython)) {
    Write-Host "Creating Python virtual environment..."
    & $pythonLauncher.Source @pythonPrefix -m venv $venvDir
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create the virtual environment."
    }
}

if (-not (Test-Path $venvPython)) {
    throw "Virtual environment Python was not found at '$venvPython'."
}

$imports = "import flask, flask_cors, flask_sqlalchemy, google.genai, httpx, openai, pydantic, requests"
& $venvPython -c $imports 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing Python dependencies..."
    & $venvPython -m pip install -r (Join-Path $backendDir "requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        throw "Installing Python dependencies failed."
    }

    & $venvPython -c $imports 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "Python dependencies are still unavailable after installation."
    }
}

$lanIp = & $venvPython -c 'import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("192.0.2.1", 9)); print(s.getsockname()[0]); s.close()' 2>$null
if ($LASTEXITCODE -ne 0) {
    $lanIp = ""
} else {
    $lanIp = ($lanIp | Out-String).Trim()
}

$backendProcess = $null
$frontendProcess = $null
$exitCode = 1

try {
    $backendProcess = Start-Process -FilePath $venvPython -ArgumentList "app.py" -WorkingDirectory $backendDir -PassThru -NoNewWindow
    $frontendArguments = '-m http.server 8000 --bind 0.0.0.0 --directory "{0}"' -f $frontendDir
    $frontendProcess = Start-Process -FilePath $venvPython -ArgumentList $frontendArguments -WorkingDirectory $rootDir -PassThru -NoNewWindow

    Write-Host "PolyGuard frontend: http://localhost:8000"
    if ($lanIp) {
        Write-Host "LAN frontend: http://${lanIp}:8000"
        Write-Host "LAN API health: http://${lanIp}:5001/api/health"
    } else {
        Write-Host "LAN URL: replace <LAN-IP> with this computer's local network address."
    }
    Write-Host "Press Ctrl+C to stop both services."

    while (-not $backendProcess.HasExited -and -not $frontendProcess.HasExited) {
        Start-Sleep -Milliseconds 500
    }

    if ($backendProcess.HasExited) {
        Write-Warning "The backend stopped (exit code $($backendProcess.ExitCode))."
    } else {
        Write-Warning "The frontend stopped (exit code $($frontendProcess.ExitCode))."
    }
} finally {
    foreach ($process in @($frontendProcess, $backendProcess)) {
        if ($null -ne $process -and -not $process.HasExited) {
            Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
        }
    }
}

exit $exitCode
