@echo off
setlocal
pushd "%~dp0" || exit /b 1
python check.py restore
if errorlevel 1 pause
popd
