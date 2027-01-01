@echo off
setlocal
cd /d "%~dp0"
set "DATA_DIR=%LOCALAPPDATA%\Parallel"
set "UV_PYTHON_INSTALL_DIR=%DATA_DIR%\python"
set "VENV_DIR=%DATA_DIR%\runtime-1"
set "PYTHON=%VENV_DIR%\Scripts\python.exe"
if not exist "%PYTHON%" goto setup
fc /b requirements.txt "%VENV_DIR%\installed.txt" >nul 2>nul
if not errorlevel 1 goto run
:setup
echo Setting up Parallel for this user. This downloads Python and app libraries once.
set "UV_TMP=%TEMP%\parallel-%RANDOM%-%RANDOM%"
mkdir "%UV_TMP%" || goto failed
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $file=Join-Path $env:UV_TMP 'uv.zip'; Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/astral-sh/uv/releases/download/0.13.15/uv-x86_64-pc-windows-msvc.zip' -OutFile $file; if ((Get-FileHash $file -Algorithm SHA256).Hash -ne 'acd56d3aa1f34368c52f7f5d3230abdf3e17f43247c396c0096821f5219b5c6c') {throw 'Setup download failed verification'}; Expand-Archive -Path $file -DestinationPath $env:UV_TMP" || goto failed
if not exist "%PYTHON%" "%UV_TMP%\uv.exe" venv --managed-python --python 3.12 "%VENV_DIR%"
if not exist "%PYTHON%" goto failed
"%UV_TMP%\uv.exe" pip install --python "%PYTHON%" --only-binary :all: -r requirements.txt || goto failed
copy /y requirements.txt "%VENV_DIR%\installed.txt" >nul
del /q "%UV_TMP%\uv.zip" "%UV_TMP%\uv.exe" "%UV_TMP%\uvx.exe" "%UV_TMP%\uvw.exe" 2>nul
rmdir "%UV_TMP%" 2>nul
:run
"%PYTHON%" -EsB app.py
if not errorlevel 1 exit /b 0
:failed
echo Parallel could not start. Check your internet connection and use 64-bit Windows.
pause
exit /b 1
