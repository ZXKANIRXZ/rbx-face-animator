@echo off
set "SRC=%~dp0KanirRBXFaceStudio.rbxmx"
set "DST=%LOCALAPPDATA%\Roblox\Plugins\KanirRBXFaceStudio.rbxmx"
if not exist "%LOCALAPPDATA%\Roblox\Plugins" mkdir "%LOCALAPPDATA%\Roblox\Plugins"
if exist "%LOCALAPPDATA%\Roblox\Plugins\RBXFaceStudio.rbxmx" del /F /Q "%LOCALAPPDATA%\Roblox\Plugins\RBXFaceStudio.rbxmx" >nul 2>&1
copy /Y "%SRC%" "%DST%" >nul
echo.
echo [OK] KanirRBXFaceStudio.rbxmx installed to Roblox Studio Plugins folder:
echo      %DST%
echo.
echo Restart Roblox Studio - 'Kanir RBX Face Importer' will appear in the Plugins tab!
pause
