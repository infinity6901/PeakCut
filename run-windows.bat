@echo off
rem Starts PeakCut on Windows with Python 3.12 in its own folder (.venv), so a newer Python on this computer
rem (3.15, say) cannot break the install. The first run sets everything up; later runs just start PeakCut.
rem Sign-in is on by default. To open straight into your dashboard on your own computer, with the videos you made before,
rem put PEAKCUT_ACCOUNTS=0 on its own line in the .env file next to this one.
cd /d "%~dp0"

if not exist ".venv\Scripts\activate.bat" (
    py -3.12 -m venv .venv
    if errorlevel 1 (
        echo.
        echo Python 3.12 was not found. Install it from https://www.python.org/downloads/ and run this again.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"
pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo Installing the requirements failed. Read the message above.
    pause
    exit /b 1
)

python -m studio.doctor
echo.
python -m studio.server
pause
