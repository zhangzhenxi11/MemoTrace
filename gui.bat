@echo off
REM ===========================================================================
REM  MemoTrace GUI exporter launcher
REM  Opens the graphical export tool (pick contacts by clicking, choose formats).
REM  ASCII-only wrapper; Chinese UI comes from the Python/tkinter app.
REM ===========================================================================

setlocal EnableExtensions
set "MEMO_DIR=E:\githubprj\MemoTrace"
set "PY=%MEMO_DIR%\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

set "PYTHONIOENCODING=utf-8"

REM Prefer the freshly decrypted DB from wcdb-key-tool if present
set "DEC=%MEMO_DIR%\..\wcdb-key-tool\decrypted"
if exist "%DEC%\message" (
    set "MT_DB_DIR=%DEC%"
    set "MT_DB_VERSION=4"
)

if not exist "%MEMO_DIR%\example\gui_exporter.py" (
    echo [X] gui_exporter.py not found under %MEMO_DIR%\example
    pause
    exit /b 1
)

echo [i] Launching MemoTrace GUI exporter...
"%PY%" "%MEMO_DIR%\example\gui_exporter.py" %*
if errorlevel 1 pause
