@echo off
cd /d "%~dp0frontend"
echo Signing in to Expo as maryyy167. Type your Expo password and press Enter (it stays invisible while typing).
call npx expo login -u maryyy167
echo.
call npx expo whoami
echo If it shows maryyy167 above, close this window and run START.bat again.
pause
