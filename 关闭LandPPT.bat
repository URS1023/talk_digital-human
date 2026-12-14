@echo off
setlocal
chcp 65001 >nul
title 关闭 LandPPT
pushd "%~dp0" || exit /b 1

if not exist ".venv\python.exe" (
    echo 未找到项目的 Python 环境，请检查 .venv 目录。
    popd
    pause
    exit /b 1
)

".venv\python.exe" -X utf8 -u "scripts\stop_landppt.py" %*
if errorlevel 1 (
    echo LandPPT 关闭失败，请查看上方信息。
    popd
    pause
    exit /b 1
)

if /i "%~1" neq "--no-wait" timeout /t 2 /nobreak >nul 2>&1
popd
exit /b 0
