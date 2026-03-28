param(
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

function Invoke-Step {
    param(
        [Parameter(Mandatory = $true)]
        [scriptblock]$Command
    )

    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code $LASTEXITCODE."
    }
}

if ($Clean) {
    foreach ($path in @("build", "dist")) {
        if (Test-Path $path) {
            Remove-Item -Recurse -Force $path
        }
    }
}

Invoke-Step { python -m pip install .[dev] }

Invoke-Step {
    python -m PyInstaller `
        --noconfirm `
        --clean `
        --windowed `
        --onefile `
        --name "AniStream Desktop" `
        --paths src `
        --collect-all customtkinter `
        --collect-submodules anipy_api `
        launch.py
}

Write-Host ""
Write-Host "Build finished:"
Write-Host "  dist\\AniStream Desktop.exe"
