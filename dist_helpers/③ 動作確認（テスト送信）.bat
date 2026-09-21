@echo off
rem 今出ている案件を1件だけ Discord へ送り、通知の見た目を確認します
cd /d "%~dp0"
chcp 65001 >nul
echo テスト通知を送信します...
echo.
"LancersBot.exe" --preview
echo.
echo 終了しました。Discord のチャンネルを確認してください。
pause
