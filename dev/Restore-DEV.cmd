@echo off
setlocal
pushd "%~dp0" || exit /b 1
python check.py restore --wait 3600
set "result=%errorlevel%"
popd
exit /b %result%
