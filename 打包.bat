@echo off
chcp 65001 >nul
title 学习复盘 - 打包工具

echo ================================================
echo   学习复盘系统 - 一键打包
echo ================================================
echo.

:: ── 配置区（按需修改） ───────────────────────────
set SCRIPT=学习复盘.py
set ICON=icon.ico
set OUTNAME=学习复盘
set CONDA_ENV=torch
:: ──────────────────────────────────────────────────

:: 激活 conda 环境
echo [1/4] 激活 conda 环境: %CONDA_ENV%
call conda activate %CONDA_ENV%
if errorlevel 1 (
    echo [错误] conda activate %CONDA_ENV% 失败
    echo        请确认环境名称正确，或用 conda env list 查看
    pause & exit /b 1
)
echo [OK] 已切换到 %CONDA_ENV% 环境

:: 检查源文件
echo.
echo [2/4] 检查文件...
if not exist "%SCRIPT%" (
    echo [错误] 找不到 %SCRIPT%，请把 bat 和 py 放在同一目录
    pause & exit /b 1
)

:: 检查图标
if exist "%ICON%" (
    echo [OK] 使用图标: %ICON%
    set ICON_FLAG=--icon="%ICON%"
) else (
    echo [提示] 未找到 %ICON%，将使用默认图标
    set ICON_FLAG=
)

:: 检查 pyinstaller
pyinstaller --version >nul 2>&1
if errorlevel 1 (
    echo [提示] 当前环境未安装 pyinstaller，正在安装...
    pip install pyinstaller
)

:: 打包
echo.
echo [3/4] 开始打包，预计 1-3 分钟...
echo.

pyinstaller --onefile --windowed --noconfirm ^
  --name="%OUTNAME%" ^
  %ICON_FLAG% ^
  --collect-all customtkinter ^
  --collect-all matplotlib ^
  --collect-all numpy ^
  --collect-all pystray ^
  --collect-all PIL ^
  --hidden-import pystray._win32 ^
  "%SCRIPT%"

if errorlevel 1 (
    echo.
    echo [失败] 打包出错，请检查上方错误信息
    pause & exit /b 1
)

:: 复制数据文件
echo.
echo [4/4] 复制数据文件到 dist\...
if exist "学习日志" (
    xcopy /E /I /Y "学习日志" "dist\学习日志" >nul
    echo [OK] 已复制 学习日志\
)
if exist "学习配置.json" (
    copy /Y "学习配置.json" "dist\" >nul
    echo [OK] 已复制 学习配置.json
)
if exist "%ICON%" (
    copy /Y "%ICON%" "dist\" >nul
    echo [OK] 已复制 %ICON%
)

echo.
echo ================================================
echo   打包完成！exe 位置: dist\%OUTNAME%.exe
echo ================================================
echo.

explorer dist
pause
