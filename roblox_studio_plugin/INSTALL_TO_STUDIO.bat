@echo off
set "SRC=%~dp0RBXFaceStudio.rbxmx"
set "DST=%LOCALAPPDATA%\Roblox\Plugins\RBXFaceStudio.rbxmx"
if not exist "%LOCALAPPDATA%\Roblox\Plugins" mkdir "%LOCALAPPDATA%\Roblox\Plugins"
copy /Y "%SRC%" "%DST%" >nul
echo.
echo [OK] RBXFaceStudio.rbxmx installed to Roblox Studio Plugins folder:
echo      %DST%
echo.
echo Restart Roblox Studio - 'RBX Face Studio' will appear in the Plugins tab!
pause
