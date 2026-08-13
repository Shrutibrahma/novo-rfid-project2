@echo off
echo =====================================================
echo   NOVO PRECISION - New PC Setup
echo =====================================================
echo.

REM --- Check Python ---
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found!
    echo.
    echo  1. Go to https://python.org/downloads
    echo  2. Download Python 3.11 or newer
    echo  3. During install CHECK "Add Python to PATH"
    echo  4. Re-run this script after installing
    echo.
    pause & exit /b 1
)
echo [OK] Python found:
python --version

echo.
echo Installing dependencies...
pip install flask numpy scikit-learn asyncua

echo.
echo [OK] All dependencies installed.
echo.
echo =====================================================
echo  DONE. You can now run:
echo    run_demo.bat  (no PLC needed - simulated data)
echo    run_live.bat  (PLC must be reachable at 192.168.150.2)
echo =====================================================
echo.
pause
