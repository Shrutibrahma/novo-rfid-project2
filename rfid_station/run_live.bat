@echo off
echo ============================================
echo   RFID Cycle Tracker — LIVE MODE
echo ============================================
echo.
echo Available COM ports:
mode
echo.
set /p PORT="Enter COM port (e.g. COM3): "
echo.
echo Keyboard tap key is set to SPACE by default.
echo Press SPACE at any time to manually register a cycle.
echo (Edit this bat file to change --key to f1, enter, etc.)
echo.
cd /d "%~dp0"
python rfid_tracker.py --port %PORT% --key space
pause
