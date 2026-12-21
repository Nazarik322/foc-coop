@echo off
setlocal
pushd "%~dp0" || exit /b 1
python check.py install
if errorlevel 1 goto failed
echo FoC DEV installed. Launching the Steam copy with diagnostic logging.
start "" "steam://rungameid/213120"
python diagnose.py --watch 900
popd
exit /b 0
:failed
echo Installation stopped. Check local\checks.jsonl.
pause
popd
exit /b 1
