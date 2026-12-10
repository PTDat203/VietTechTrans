@echo off
setlocal
cd /d "%~dp0..\.."
if errorlevel 1 exit /b 2
set "PYTHONPATH=%CD%\src"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "USE_TF=0"
set "USE_FLAX=0"
set "PHASE3_PYTHON=C:\Users\ADMIN\anaconda3\envs\envi-it-mt-phase6-gpu\python.exe"
if not exist "%PHASE3_PYTHON%" exit /b 2
"%PHASE3_PYTHON%" -B -u -m core9.phase03.cli %*
exit /b %ERRORLEVEL%
