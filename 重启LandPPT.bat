@echo off
setlocal
chcp 65001 >nul
title LandPPT
pushd "%~dp0" || exit /b 1

if not exist ".venv\conda-meta\history" (
    echo 未找到项目的 Conda 环境，请检查 .venv 目录。
    popd
    pause
    exit /b 1
)

echo 正在重启 LandPPT，请稍候...
".venv\python.exe" -X utf8 -u "scripts\stop_landppt.py"
if errorlevel 1 (
    echo 停止现有 LandPPT 实例失败，已取消重启，请查看上方信息。
    popd
    pause
    exit /b 1
)

where.exe conda.bat >nul 2>&1
if not errorlevel 1 call conda.bat activate "%CD%\.venv"
if errorlevel 1 (
    echo 将直接使用项目的 Conda 环境 .venv。
    set "PATH=%CD%\.venv;%CD%\.venv\Library\bin;%CD%\.venv\Scripts;%PATH%"
)

".venv\python.exe" -X utf8 -u "scripts\start_landppt.py" %*
if errorlevel 1 (
    echo LandPPT 启动失败，请查看上方信息。
    popd
    pause
    exit /b 1
)
popd
exit /b 0
