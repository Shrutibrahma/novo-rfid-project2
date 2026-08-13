@echo off
echo ============================================
echo   RFID Cycle Tracker — DEMO MODE
echo   Simulated taps every ~6 seconds
echo ============================================
cd /d "%~dp0"
python rfid_tracker.py --demo
pause
