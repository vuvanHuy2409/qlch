@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
echo ============================================================
echo   DONG GOI PHAN MEM THANH LUONG MOBILE RA FILE .EXE (WINDOWS)
echo ============================================================

if not exist .venv_win (
    echo [1/3] Dang tao moi truong ao Python...
    python -m venv .venv_win
)

echo [2/3] Dang cai dat thu vien can thiet...
call .venv_win\Scripts\activate.bat
pip install -r requirements.txt

echo [3/3] Dang tien hanh build ThanhLuongMobile.exe...
python build_exe.py

echo.
echo Hoan tat! Mo thu muc dist\ThanhLuongMobile\ de chay ThanhLuongMobile.exe
pause
