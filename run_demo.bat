@echo off
echo =====================================================
echo   NOVO PRECISION - Production Intelligence Platform
echo =====================================================
echo.
echo Checking Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Install from https://python.org
    pause & exit /b 1
)
echo Installing / verifying dependencies...
pip install -q flask numpy scikit-learn asyncua
echo.
echo Starting in DEMO mode (no PLC required)...
echo Dashboard will open at: http://localhost:5000
echo Press Ctrl+C to stop.
echo.
python novo_intelligence.py --demo
pause
