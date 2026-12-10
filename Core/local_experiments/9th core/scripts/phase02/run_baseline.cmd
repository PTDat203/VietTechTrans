@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul

rem Edit RUN_ID before a new attempt. Never reuse or delete an old run.
set "RUN_ID=r4-teacher-cmd-20261204-001"
set "PYTHON_EXE=C:\Users\ADMIN\anaconda3\envs\envi-it-mt-phase6-gpu\python.exe"
set "PS_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
for %%I in ("%~dp0..\..") do set "PROJECT_ROOT=%%~fI"
cd /d "%PROJECT_ROOT%" || exit /b 2

set "CONFIG=artifacts/phase02/r4-cap-policy-20261204-001/teacher-evaluation.json"
set "PROOF=artifacts/phase02/r4-cap-policy-20261204-001/gpu-preflight.json"
set "PROOF_SHA=11e7736c5964f7890bf49587782a4a990c019dbdaa0b6a8f07822e68ef0dec93"
set "JOB_DIR=jobs\phase02\%RUN_ID%"
set "LOG_DIR=artifacts\phase02\manual-cmd\%RUN_ID%"

if not exist "%PYTHON_EXE%" (echo ERROR: CUDA Python not found.& exit /b 2)
if not exist "%PS_EXE%" (echo ERROR: PowerShell for console logging not found.& exit /b 2)
if not exist "%CONFIG%" (echo ERROR: Pinned config not found.& exit /b 2)
if not exist "%PROOF%" (echo ERROR: Pinned preflight proof not found.& exit /b 2)
if exist "%JOB_DIR%\" (echo ERROR: Run already exists. Change RUN_ID; baseline cannot resume.& exit /b 2)
if exist "%LOG_DIR%\" (echo ERROR: Log folder already exists. Change RUN_ID.& exit /b 2)
mkdir "%LOG_DIR%" || exit /b 2

set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "PYTHONUTF8=1"
echo BASELINE INFERENCE ONLY - no teacher training, no test split.
echo Run: %RUN_ID%
echo Console log: %LOG_DIR%\baseline.log
echo Ctrl+C stops this attempt. An incomplete baseline has no resume support.

rem PowerShell only tees stdout/stderr to the console and a log; it does not select another model/config.
"%PS_EXE%" -NoProfile -Command "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); $OutputEncoding = [Console]::OutputEncoding; & '%PYTHON_EXE%' '-u' '-B' 'scripts/phase02/teacher.py' 'baseline-validation' '--config' '%CONFIG%' '--project-root' '%PROJECT_ROOT%' '--run-id' '%RUN_ID%' '--preflight-ref' '%PROOF%' '--preflight-sha256' '%PROOF_SHA%' '--execute' 2>&1 | Tee-Object -FilePath '%LOG_DIR%\baseline.log'; $code = $LASTEXITCODE; if ($null -eq $code) { exit 2 }; exit $code"
set "RESULT=%ERRORLEVEL%"
>"%LOG_DIR%\exitcode.txt" echo %RESULT%
if not "%RESULT%"=="0" (echo Baseline stopped or failed. Preserve this run and log.& exit /b %RESULT%)
if not exist "%JOB_DIR%\evaluation\validation\baseline\report.json" (echo No completed report found. Do not mark this run completed.& exit /b 3)
echo Baseline finished. No training or test was started.
echo Report: %JOB_DIR%\evaluation\validation\baseline\report.json
echo Predictions: %JOB_DIR%\evaluation\validation\baseline\predictions.jsonl
exit /b 0
