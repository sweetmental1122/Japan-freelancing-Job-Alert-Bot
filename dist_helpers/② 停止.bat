@echo off
rem 動いている LancersBot を安全に終了します
cd /d "%~dp0"
chcp 65001 >nul

tasklist /FI "IMAGENAME eq LancersBot.exe" | find /I "LancersBot.exe" >nul
if errorlevel 1 (
  echo LancersBot は動いていません。
  timeout /t 3 >nul
  exit /b 0
)

echo 停止を指示しています...
if not exist "data" mkdir "data"
echo stop> "data\STOP"

rem 最大15秒まで、安全に終了するのを待つ
for /L %%i in (1,1,15) do (
  timeout /t 1 >nul
  tasklist /FI "IMAGENAME eq LancersBot.exe" | find /I "LancersBot.exe" >nul
  if errorlevel 1 (
    echo LancersBot を停止しました。
    del "data\STOP" >nul 2>&1
    timeout /t 3 >nul
    exit /b 0
  )
)

echo 応答がないため強制終了します...
taskkill /IM LancersBot.exe /F >nul 2>&1
del "data\STOP" >nul 2>&1
echo 停止しました。
timeout /t 3 >nul
