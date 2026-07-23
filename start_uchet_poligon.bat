@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
title Uchet Poligona

if not exist "run_qt.py" goto missing_app
if exist ".venv\Scripts\python.exe" goto check_packages

where py >nul 2>nul
if not errorlevel 1 goto create_with_py

where python >nul 2>nul
if not errorlevel 1 goto create_with_python

goto missing_python

:create_with_py
py -3 -c "import sys" >nul 2>nul
if errorlevel 1 goto try_python
echo Creating the local Python environment...
py -3 -m venv ".venv"
if errorlevel 1 goto setup_failed
goto install_packages

:try_python
where python >nul 2>nul
if errorlevel 1 goto missing_python

:create_with_python
python -c "import sys" >nul 2>nul
if errorlevel 1 goto missing_python
echo Creating the local Python environment...
python -m venv ".venv"
if errorlevel 1 goto setup_failed
goto install_packages

:check_packages
".venv\Scripts\python.exe" -c "import PyQt6, openpyxl" >nul 2>nul
if not errorlevel 1 goto run_app

:install_packages
echo Installing required packages. Internet access may be needed...
".venv\Scripts\python.exe" -m pip install -r "requirements.txt"
if errorlevel 1 goto packages_failed

:run_app
".venv\Scripts\python.exe" "run_qt.py"
set "APP_EXIT_CODE=%ERRORLEVEL%"
if not "%APP_EXIT_CODE%"=="0" goto app_failed
exit /b 0

:missing_app
echo ERROR: run_qt.py was not found next to this BAT file.
echo Current folder: %CD%
goto show_error

:missing_python
echo ERROR: Python 3 is not installed or is not available.
echo Install Python 3.11 from python.org and enable Add Python to PATH.
goto show_error

:setup_failed
echo ERROR: Could not create the local .venv environment.
goto show_error

:packages_failed
echo ERROR: Could not install packages from requirements.txt.
echo Check the internet connection and the messages above.
goto show_error

:app_failed
echo.
echo ERROR: The application stopped with code %APP_EXIT_CODE%.
echo The messages above may explain the problem.

:show_error
echo.
pause
exit /b 1
