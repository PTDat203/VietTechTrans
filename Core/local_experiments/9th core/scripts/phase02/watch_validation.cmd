@echo off
setlocal
for %%I in ("%~dp0..\..") do set "PROJECT_ROOT=%%~fI"
set "PYTHON_EXE=C:\Users\ADMIN\anaconda3\envs\envi-it-mt-phase6-gpu\python.exe"
if not exist "%PYTHON_EXE%" (echo ERROR: Pinned Python not found.& exit /b 2)
set "PYTHONUTF8=1"
"%PYTHON_EXE%" -u -B "%PROJECT_ROOT%\scripts\phase02\watch_validation.py" %*
exit /b %ERRORLEVEL%
