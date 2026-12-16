# Run each HomeCare test type separately (PowerShell).
# Usage (from the backend folder):
#   .\run_tests.ps1 unit        -> unit testing         (tests/test_unit.py)
#   .\run_tests.ps1 whitebox    -> white box testing    (tests/test_whitebox.py)
#   .\run_tests.ps1 functional  -> functional/black box (tests/test_api_functional.py)
#   .\run_tests.ps1 integration -> integration testing  (tests/test_integration.py)
#   .\run_tests.ps1 system      -> overall system e2e   (tests/e2e_flow.py)
#   .\run_tests.ps1 regression  -> regression testing   (tests/test_regression.py)
#   .\run_tests.ps1 retest      -> retesting defects    (tests/test_retest.py)
#   .\run_tests.ps1 all         -> every type, one after the other
#
# API tests need the local server running first:
#   .\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# Logs are saved in backend\test-logs\<type>.txt

param([string]$Type = "help")

Set-Location -Path $PSScriptRoot
$py = ".\venv\Scripts\python.exe"
$apiBase = "http://127.0.0.1:8000/api/v1"
$out = "test-logs"
New-Item -ItemType Directory -Force -Path $out | Out-Null

function Run-Type([string]$t) {
    $log = Join-Path $out "$t.txt"
    Write-Host "=== $t testing ==="
    switch ($t) {
        "unit"        { & $py -m pytest -v tests/test_unit.py *> $log }
        "whitebox"    { & $py -m pytest -v tests/test_whitebox.py *> $log }
        "functional"  { & $py -m pytest -v tests/test_api_functional.py *> $log }
        "integration" { & $py -m pytest -v tests/test_integration.py *> $log }
        "system"      { & $py tests/e2e_flow.py --base $apiBase *> $log }
        "regression"  { & $py -m pytest -v tests/test_regression.py *> $log }
        "retest"      { & $py -m pytest -v tests/test_retest.py *> $log }
        default       { Write-Host "Unknown type: $t"; return 2 }
    }
    $code = $LASTEXITCODE
    Get-Content $log -Tail 3 | ForEach-Object { Write-Host $_ }
    Write-Host "Log: backend\$out\$t.txt (exit $code)"
    Write-Host ""
    return $code
}

if ($Type -in @("help", "-h", "--help")) {
    Get-Content $PSCommandPath | Where-Object { $_ -match '^# ' } | ForEach-Object { $_ -replace '^# ?', '' }
}
elseif ($Type -eq "all") {
    foreach ($t in @("unit", "whitebox", "functional", "integration", "system", "regression", "retest")) {
        Run-Type $t | Out-Null
    }
}
else {
    Run-Type $Type | Out-Null
}
