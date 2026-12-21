@echo off
setlocal
pushd "%~dp0" || exit /b 1
python check.py install --wait 3600
if not "%errorlevel%"=="0" goto failed
echo FoC DEV verified. The game will not be launched.
python diagnose.py
set "result=%errorlevel%"
popd
exit /b %result%
:failed
echo Installation stopped. Check local\checks.jsonl.
popd
exit /b 1
