@echo off
title Build Chess-AI Windows Executable
echo Installing/checking PyInstaller...
python -m pip install pyinstaller
if errorlevel 1 (
    echo Failed to install PyInstaller.
    pause
    exit /b 1
)

echo Building Chess-AI.exe...
python -m PyInstaller --noconfirm --onefile --windowed --name "Chess-AI" ^
    --paths src ^
    --add-data "assets;assets" ^
    --add-data "src\stockfish.exe;src" ^
    src\main.py

echo.
echo Build complete. Output: dist\Chess-AI.exe
pause
