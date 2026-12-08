<#
.SYNOPSIS
    1-word task runner for SmartVault (NextGenFS) development.
.EXAMPLE
    .\dev.ps1 ui    # Fast desktop UI tests (-q --tb=short)
    .\dev.ps1 test  # Full pre-merge pytest -v suite
    .\dev.ps1 lint  # Ruff syntax/import check on src and tests
    .\dev.ps1 run   # Launch SmartVault desktop app
    .\dev.ps1 snap  # Capture UI snapshots into .tmp_snapshots/ (add --native or --real)
    .\dev.ps1 smoke # Sample 3 random real images + 2 real docs from local index & verify real queries
    .\dev.ps1 icons # Regenerate Windows .ico and MSIX PNGs from packaging/assets/app_icon.svg
    .\dev.ps1 build # Build standalone Windows app bundle into dist/<AppName>/
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet("ui", "test", "lint", "run", "snap", "smoke", "icons", "build")]
    [string]$Task = "ui",

    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs
)

$ErrorActionPreference = "Stop"
$Python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    throw "Virtual environment not found at $Python"
}

$UiTests = @(
    "tests/test_design_system.py",
    "tests/test_desktop_window.py",
    "tests/test_desktop_phase2.py",
    "tests/test_desktop_phase3.py",
    "tests/test_desktop_workers.py",
    "tests/test_ui_shell_phase2.py",
    "tests/test_ui_geometry.py"
)

switch ($Task) {
    "ui" {
        & $Python -m pytest -q --tb=short @UiTests @ExtraArgs
        exit $LASTEXITCODE
    }
    "test" {
        & $Python -m pytest -v @ExtraArgs
        exit $LASTEXITCODE
    }
    "lint" {
        & $Python -m ruff check --select E9,F src tests @ExtraArgs
        exit $LASTEXITCODE
    }
    "run" {
        & $Python -m sfs.cli desktop @ExtraArgs
        exit $LASTEXITCODE
    }
    "snap" {
        & $Python (Join-Path $PSScriptRoot "scripts\capture_ui_snapshots.py") @ExtraArgs
        exit $LASTEXITCODE
    }
    "smoke" {
        & $Python (Join-Path $PSScriptRoot "scripts\real_library_smoke.py") @ExtraArgs
        exit $LASTEXITCODE
    }
    "icons" {
        & $Python (Join-Path $PSScriptRoot "scripts\generate_icons.py") @ExtraArgs
        exit $LASTEXITCODE
    }
    "build" {
        & $Python (Join-Path $PSScriptRoot "scripts\generate_icons.py")
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & $Python -m PyInstaller --noconfirm --clean (Join-Path $PSScriptRoot "packaging\smartvault.spec") @ExtraArgs
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        $appExe = (& $Python -c "from sfs.__version__ import APP_EXE_NAME; print(APP_EXE_NAME)").Trim()
        $exe = Join-Path $PSScriptRoot "dist\$appExe\$appExe.exe"
        Write-Host "Running frozen self-test from TEMP: $exe --self-test" -ForegroundColor Cyan
        Push-Location $env:TEMP
        try {
            $p = Start-Process -FilePath $exe -ArgumentList "--self-test" -Wait -PassThru
            $code = $p.ExitCode
        } finally {
            Pop-Location
        }
        if ($code -ne 0) {
            throw "Frozen self-test FAILED (exit code $code). Check %LOCALAPPDATA%\NextGenFileSystem\logs\startup-error.log"
        }
        Write-Host "Frozen self-test PASSED (exit code 0)" -ForegroundColor Green
        exit 0
    }
}
