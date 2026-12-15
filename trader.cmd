@echo off
setlocal
set "PY_EXE=C:\Users\emmm\AppData\Local\Programs\Python\Python312\python.exe"
if exist "%PY_EXE%" (
    "%PY_EXE%" "%~dp0trader.py" %*
) else (
    python "%~dp0trader.py" %*
)
exit /b %ERRORLEVEL%
