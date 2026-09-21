@echo off
rem LancersBot をバックグラウンドで起動します（画面は出ません）
cd /d "%~dp0"
start "" "LancersBot.exe"
echo LancersBot を起動しました。画面には表示されずに動き続けます。
echo 停止するときは「(2) 停止.bat」を実行してください。
timeout /t 4 >nul
