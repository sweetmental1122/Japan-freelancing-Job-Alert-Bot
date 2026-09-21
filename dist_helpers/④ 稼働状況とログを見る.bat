@echo off
rem 動作中かどうかと、最近のログを表示します
cd /d "%~dp0"
chcp 65001 >nul
echo ============ 起動しているか ============
tasklist /FI "IMAGENAME eq LancersBot.exe" | find /I "LancersBot.exe" >nul
if errorlevel 1 (echo   → 動いていません) else (echo   → 動いています)
echo.
echo ============ 最後の巡回時刻 ============
if exist "data\status_system.json" (type "data\status_system.json") else (echo   まだ記録がありません)
if exist "data\status_web.json" (type "data\status_web.json")
echo.
echo ============ 最近のログ ============
powershell -NoProfile -Command "if (Test-Path 'logs\lancers_bot.log') { Get-Content 'logs\lancers_bot.log' -Tail 25 } else { '  ログがまだありません' }"
echo.
pause
