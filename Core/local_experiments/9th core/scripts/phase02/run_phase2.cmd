@echo off
setlocal
rem Each invocation runs exactly one explicit action. No baseline restart, automatic next stage or download.
if "%~1"=="" (echo Usage: run_phase2.cmd ACTION. Merge A: merge-a or verify-merged-validation-a. Each action is separate.& exit /b 2)
set "ACTION=%~1"
set "VALID_ACTION="
for %%A in (ready train pause resume checkpoint-validation review-prepare select merge verify-merged-validation prepare-release freeze test handoff prepare-test-v2 test-v2 handoff-v2 merge-a verify-merged-validation-a freeze-a test-a handoff-a) do if "%ACTION%"=="%%A" set "VALID_ACTION=1"
if not defined VALID_ACTION (echo ERROR: Unknown action.& exit /b 2)
for %%I in ("%~dp0..\..") do set "PROJECT_ROOT=%%~fI"
cd /d "%PROJECT_ROOT%" || exit /b 2
set "PYTHON_EXE=C:\Users\ADMIN\anaconda3\envs\envi-it-mt-phase6-gpu\python.exe"
if not exist "%PYTHON_EXE%" (echo ERROR: Pinned Python not found.& exit /b 2)
set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "PYTHONUTF8=1"
echo Phase 2 - action: %ACTION%
echo One action only. Training progress/checkpoints are saved in the pinned run folder.
"%PYTHON_EXE%" -u -B scripts\phase02\manual.py "%ACTION%"
exit /b %ERRORLEVEL%
