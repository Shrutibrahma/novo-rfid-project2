@echo off
echo =====================================================
echo   NOVO PRECISION - LIVE MODE (PLC @ 192.168.150.2)
echo =====================================================
echo.
echo Make sure this PC is on the same network as the PLC.
echo Pinging PLC...
ping -n 1 192.168.150.2 >nul 2>&1
if errorlevel 1 (
    echo WARNING: PLC not responding to ping.
    echo Continuing anyway - OPC-UA may still connect.
    echo.
)
pip install -q flask numpy scikit-learn asyncua
echo Starting LIVE mode...
echo Dashboard: http://localhost:5000
echo.
python novo_intelligence.py --live
pause
