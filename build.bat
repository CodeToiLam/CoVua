@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title Dong Goi Chess Assistant v3 (Humiliate + Maia3-23M + Stockfish Universal)

cd /d "%~dp0"

echo ======================================================================
echo     DONG GOI CHESS ASSISTANT v3 (HUMILIATE + HUMAN MIMICRY .EXE)
echo ======================================================================
echo.

:: 1. Kiem tra Stockfish Universal & Maia3-23M tren local
if exist "stockfish-windows-x86-64-universal.exe" (
    echo [OK] Da tim thay Stockfish: stockfish-windows-x86-64-universal.exe
) else (
    echo [CANH BAO] Chua thay stockfish-windows-x86-64-universal.exe ngay canh thu muc nay!
)

if exist "UofTCSSLab__Maia3-23M" (
    echo [OK] Da tim thay model Maia3-23M offline: UofTCSSLab__Maia3-23M
) else if exist "maia3_models\UofTCSSLab__Maia3-23M" (
    echo [OK] Da tim thay model Maia3-23M tai maia3_models\UofTCSSLab__Maia3-23M
) else (
    echo [CANH BAO] Chua thay thu muc UofTCSSLab__Maia3-23M - Tool se dung thu muc maia3_models.
)

:: 2. Tim Python
set "PY_CMD="
where python >nul 2>nul
if %errorlevel% equ 0 (
    set "PY_CMD=python"
) else (
    where py >nul 2>nul
    if !errorlevel! equ 0 set "PY_CMD=py"
)

if "%PY_CMD%"=="" (
    echo [LOI] Khong tim thay Python trong PATH!
    pause
    exit /b 1
)

if not exist "chess_assistant.py" (
    echo [LOI] Khong tim thay chess_assistant.py!
    pause
    exit /b 1
)

if not exist "human_logic.py" (
    echo [LOI] Khong tim thay human_logic.py v3.0!
    pause
    exit /b 1
)

%PY_CMD% -m PyInstaller --version >nul 2>nul
if %errorlevel% neq 0 (
    echo [INFO] Dang cai dat PyInstaller...
    %PY_CMD% -m pip install --upgrade pyinstaller
)

taskkill /F /IM "ChessAssistant.exe" >nul 2>nul

echo.
echo [DONG GOI] Dang bien dich ChessAssistant.exe (bao gom human_logic + local_upgrade_bridge)...
%PY_CMD% -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "ChessAssistant" ^
    --distpath "." ^
    --workpath "build_tmp" ^
    --specpath "build_tmp" ^
    --hidden-import "PyQt6.sip" ^
    --hidden-import "PyQt6.QtCore" ^
    --hidden-import "PyQt6.QtGui" ^
    --hidden-import "PyQt6.QtWidgets" ^
    --hidden-import "chess" ^
    --hidden-import "chess.engine" ^
    --hidden-import "mss" ^
    --hidden-import "cv2" ^
    --hidden-import "numpy" ^
    --hidden-import "human_logic" ^
    --hidden-import "local_upgrade_bridge" ^
    --hidden-import "sqlite3" ^
    --exclude-module "torch" ^
    --exclude-module "torchvision" ^
    --exclude-module "torchaudio" ^
    --exclude-module "maia3" ^
    --exclude-module "matplotlib" ^
    --exclude-module "scipy" ^
    --exclude-module "pandas" ^
    --exclude-module "tkinter" ^
    "chess_assistant.py"

if %errorlevel% neq 0 (
    echo [LOI] Dong goi that bai!
    if exist "build_tmp" rmdir /s /q "build_tmp"
    pause
    exit /b 1
)

if exist "build_tmp" rmdir /s /q "build_tmp"
echo.
echo ======================================================================
echo   [THANH CONG] Da tao ChessAssistant.exe (v3.0 Humiliate + Maia3-23M)
echo ======================================================================
set /p RUN_NOW="Chay thu ChessAssistant.exe ngay bay gio? (Y/N): "
if /i "%RUN_NOW%"=="Y" start "" "%~dp0ChessAssistant.exe"
exit /b 0
