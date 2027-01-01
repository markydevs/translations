@echo off
setlocal
start "" "%~dp0runtime\python\pythonw.exe" -I -B "%~dp0runtime\boot.py" %*
