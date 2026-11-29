@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title Dong Goi Chess Assistant ra File .EXE

cd /d "%~dp0"

echo ======================================================================
echo           CÔNG CỤ ĐÓNG GÓI TỰ ĐỘNG CHESS ASSISTANT (.EXE)
echo ======================================================================
echo.

:: 1. Tim Python tren may
set "PY_CMD="
where python >nul 2>nul
if %errorlevel% equ 0 (
    set "PY_CMD=python"
) else (
    where py >nul 2>nul
    if !errorlevel! equ 0 (
        set "PY_CMD=py"
    )
)

if "%PY_CMD%"=="" (
    echo [LỖI] Không tìm thấy Python trong PATH! Hãy cài đặt Python trước.
    pause
    exit /b 1
)

echo [1/5] Đang sử dụng trình biên dịch: %PY_CMD%
if not exist "chess_assistant.py" (
    echo [LỖI] Không tìm thấy file chess_assistant.py trong thư mục này!
    pause
    exit /b 1
)

:: 2. Kiem tra va cai dat PyInstaller neu chua co
echo [2/5] Kiểm tra công cụ đóng gói PyInstaller...
%PY_CMD% -m PyInstaller --version >nul 2>nul
if %errorlevel% neq 0 (
    echo       Chưa có PyInstaller. Đang tự động cài đặt PyInstaller...
    %PY_CMD% -m pip install --upgrade pyinstaller
    if !errorlevel! neq 0 (
        echo [LỖI] Không thể cài đặt PyInstaller! Hãy kiểm tra kết nối mạng.
        pause
        exit /b 1
    )
)

:: 3. Tat file ChessAssistant.exe cu neu dang chay
taskkill /F /IM "ChessAssistant.exe" >nul 2>nul

:: 4. Tien hanh dong goi ra file .EXE
echo [3/5] Đang đóng gói chess_assistant.py thành ChessAssistant.exe...
echo       (Quá trình này mất khoảng 30 - 60 giây, vui lòng đợi...)
echo.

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
    --hidden-import "sqlite3" ^
    --exclude-module "torch" ^
    --exclude-module "torchvision" ^
    --exclude-module "torchaudio" ^
    --exclude-module "maia3" ^
    --exclude-module "matplotlib" ^
    --exclude-module "scipy" ^
    --exclude-module "pandas" ^
    --exclude-module "tkinter" ^
    --exclude-module "IPython" ^
    --exclude-module "notebook" ^
    "chess_assistant.py"

if %errorlevel% neq 0 (
    echo.
    echo [LỖI] Quá trình đóng gói gặp sự cố! Hãy xem thông báo lỗi phía trên.
    if exist "build_tmp" rmdir /s /q "build_tmp"
    pause
    exit /b 1
)

:: 5. Don dep thu muc tam
echo.
echo [4/5] Đang dọn dẹp các file tạm (build_tmp)...
if exist "build_tmp" rmdir /s /q "build_tmp"

echo [5/5] HOÀN TẤT!
echo ======================================================================
echo   [THÀNH CÔNG] Đã tạo file: %~dp0ChessAssistant.exe
echo   (File .exe nằm ngay cạnh stockfish và các file cấu hình của bạn)
echo ======================================================================
echo.

set /p RUN_NOW="Bạn có muốn chạy thử ChessAssistant.exe ngay bây giờ không? (Y/N): "
if /i "%RUN_NOW%"=="Y" (
    start "" "%~dp0ChessAssistant.exe"
)

exit /b 0