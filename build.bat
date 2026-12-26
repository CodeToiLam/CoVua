@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title Dong Goi Shiro v4.8.1 (Stickers + Calibration v4.8 + Dark Zinc + qwebp/qsvg)

cd /d "%~dp0"

echo ======================================================================
echo   DONG GOI SHIRO v4.8.1 (MAIA3-79M + STICKERS + QWEBP/QSVG AVATAR)
echo ======================================================================
echo.

:: 1. Kiem tra Stockfish Universal & Maia3-79M tren local
if exist "stockfish-windows-x86-64-universal.exe" (
    echo [OK] Da tim thay Stockfish: stockfish-windows-x86-64-universal.exe
) else (
    echo [CANH BAO] Chua thay stockfish-windows-x86-64-universal.exe ngay canh thu muc nay!
)

if exist "UofTCSSLab__Maia3-79M" (
    echo [OK] Da tim thay model Maia3-79M offline: UofTCSSLab__Maia3-79M
) else if exist "maia3_models\UofTCSSLab__Maia3-79M" (
    echo [OK] Da tim thay model Maia3-79M tai maia3_models\UofTCSSLab__Maia3-79M
) else if exist "UofTCSSLab__Maia3-23M" (
    echo [OK] Da tim thay model Maia3-23M offline: UofTCSSLab__Maia3-23M
) else if exist "maia3_models\UofTCSSLab__Maia3-23M" (
    echo [OK] Da tim thay model Maia3-23M tai maia3_models\UofTCSSLab__Maia3-23M
) else (
    echo [CANH BAO] Chua thay thu muc Maia3 offline - Tool se dung thu muc maia3_models.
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
    echo [LOI] Khong tim thay human_logic.py v4.1!
    pause
    exit /b 1
)

if not exist "fair_play_monitor.py" (
    echo [LOI] Khong tim thay fair_play_monitor.py!
    pause
    exit /b 1
)

:: 3. Tu dong tao file icon phantom_chess.ico da do phan giai (16..256px) neu chua co!
if not exist "phantom_chess.ico" (
    if exist "generate_phantom_icon.py" (
        echo [ICON] Dang tao file icon phantom_chess.ico chuan Windows...
        %PY_CMD% generate_phantom_icon.py phantom_chess.ico
    )
)

set "ICON_ARGS="
if exist "phantom_chess.ico" (
    echo [OK] Da nap bieu tuong ung dung: phantom_chess.ico
    set "ICON_ARGS=--icon "%~dp0phantom_chess.ico" --add-data "%~dp0phantom_chess.ico;.""
) else (
    echo [CANH BAO] Khong tim thay phantom_chess.ico - Hay de generate_phantom_icon.py chung thu muc!
)

%PY_CMD% -m PyInstaller --version >nul 2>nul
if %errorlevel% neq 0 (
    echo [INFO] Dang cai dat PyInstaller...
    %PY_CMD% -m pip install --upgrade pyinstaller
)

taskkill /F /IM "ChessAssistant.exe" >nul 2>nul

set "AVATAR_ARGS="
if exist "public\assets\shiro_clips" (
    echo [OK] Da tim thay thu muc clips: public\assets\shiro_clips
    set "AVATAR_ARGS=!AVATAR_ARGS! --add-data "%~dp0public\assets\shiro_clips;public\assets\shiro_clips""
)
if exist "public\assets\shiro_portraits" (
    echo [OK] Da tim thay thu muc chan dung SVG: public\assets\shiro_portraits
    set "AVATAR_ARGS=!AVATAR_ARGS! --add-data "%~dp0public\assets\shiro_portraits;public\assets\shiro_portraits""
)
if exist "public\assets\shiro_stickers" (
    echo [OK] Da tim thay thu muc sticker bieu cam: public\assets\shiro_stickers
    set "AVATAR_ARGS=!AVATAR_ARGS! --add-data "%~dp0public\assets\shiro_stickers;public\assets\shiro_stickers""
)
if exist "public\assets\aistudio\goat_b93bd0ac.png" (
    echo [OK] Da tim thay anh chan dung mac dinh: public\assets\aistudio\goat_b93bd0ac.png
    set "AVATAR_ARGS=!AVATAR_ARGS! --add-data "%~dp0public\assets\aistudio\goat_b93bd0ac.png;public\assets\aistudio""
)

set "OUT_DIR=."
for %%I in ("%CD%") do (
    if /i "%%~nxI"=="build" set "OUT_DIR=.."
)

set "SHARED_JSON_ARGS="
if exist "shared_overlay_ui_spec.json" (
    echo [OK] Da nhung cau hinh UI Dark Zinc: shared_overlay_ui_spec.json
    set "SHARED_JSON_ARGS=!SHARED_JSON_ARGS! --add-data "%~dp0shared_overlay_ui_spec.json;.""
) else (
    echo [CANH BAO] Chua thay shared_overlay_ui_spec.json!
)
if exist "shared_shiro_dialogue_bank_v47.json" (
    echo [OK] Da nhung kho thoai v4.7: shared_shiro_dialogue_bank_v47.json
    set "SHARED_JSON_ARGS=!SHARED_JSON_ARGS! --add-data "%~dp0shared_shiro_dialogue_bank_v47.json;.""
) else (
    echo [LOI] Khong tim thay shared_shiro_dialogue_bank_v47.json!
    pause
    exit /b 1
)

:: Tu dong do tim plugin qwebp.dll va qsvg.dll cua PyQt6 de ho tro animated WebP va chan dung SVG
set "IMG_PLUGIN_ARGS="
for /f "usebackq delims=" %%I in (`%PY_CMD% -c "import os, PyQt6.QtCore as c; d = os.path.join(c.QLibraryInfo.path(c.QLibraryInfo.LibraryPath.PluginsPath), 'imageformats'); print(os.path.join(d, 'qwebp.dll') if os.path.exists(os.path.join(d, 'qwebp.dll')) else '')" 2^>nul`) do (
    if not "%%I"=="" (
        echo [OK] Da nhung plugin anh dong PyQt6: %%I
        set "IMG_PLUGIN_ARGS=!IMG_PLUGIN_ARGS! --add-binary "%%I;PyQt6\Qt6\plugins\imageformats""
    )
)
for /f "usebackq delims=" %%I in (`%PY_CMD% -c "import os, PyQt6.QtCore as c; d = os.path.join(c.QLibraryInfo.path(c.QLibraryInfo.LibraryPath.PluginsPath), 'imageformats'); print(os.path.join(d, 'qsvg.dll') if os.path.exists(os.path.join(d, 'qsvg.dll')) else '')" 2^>nul`) do (
    if not "%%I"=="" (
        echo [OK] Da nhung plugin SVG PyQt6: %%I
        set "IMG_PLUGIN_ARGS=!IMG_PLUGIN_ARGS! --add-binary "%%I;PyQt6\Qt6\plugins\imageformats""
    )
)

echo.
echo [DONG GOI] Dang bien dich ChessAssistant.exe (Shiro v4.8.1 + Stickers + qwebp/qsvg + Safety Locks)...
%PY_CMD% -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "ChessAssistant" ^
    %ICON_ARGS% ^
    %AVATAR_ARGS% ^
    %SHARED_JSON_ARGS% ^
    %IMG_PLUGIN_ARGS% ^
    --distpath "%OUT_DIR%" ^
    --workpath "build_tmp" ^
    --specpath "build_tmp" ^
    --hidden-import "PyQt6.sip" ^
    --hidden-import "PyQt6.QtCore" ^
    --hidden-import "PyQt6.QtGui" ^
    --hidden-import "PyQt6.QtWidgets" ^
    --hidden-import "PyQt6.QtSvg" ^
    --hidden-import "chess" ^
    --hidden-import "chess.engine" ^
    --hidden-import "mss" ^
    --hidden-import "cv2" ^
    --hidden-import "numpy" ^
    --hidden-import "human_logic" ^
    --hidden-import "local_upgrade_bridge" ^
    --hidden-import "shiro_nim_client" ^
    --hidden-import "shiro_neural_core" ^
    --hidden-import "shiro_facets_plan" ^
    --hidden-import "shiro_avatar_director" ^
    --hidden-import "shiro_commentary_director" ^
    --hidden-import "shiro_lichess_gate" ^
    --hidden-import "fair_play_monitor" ^
    --hidden-import "fair_play_baseline" ^
    --hidden-import "config_store" ^
    --hidden-import "overlay_widgets" ^
    --hidden-import "auto_player" ^
    --hidden-import "engine_core" ^
    --hidden-import "generate_phantom_icon" ^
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
:: Lam moi Icon Cache cua Windows Explorer de thay icon moi ngay lap tuc
ie4uinit.exe -show >nul 2>nul
echo.
echo ======================================================================
echo   [THANH CONG] Da tao %OUT_DIR%\ChessAssistant.exe (Shiro v4.8.1 + Maia3-79M + Stickers + qwebp/qsvg!)
echo   Meo: Neu Windows chua doi icon ngay, hay F5 hoac copy exe ra thu muc khac
echo ======================================================================
set /p RUN_NOW="Chay thu ChessAssistant.exe ngay bay gio? (Y/N): "
if /i "%RUN_NOW%"=="Y" start "" "%OUT_DIR%\ChessAssistant.exe"
exit /b 0
