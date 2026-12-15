@echo off
title RBX Facepack Exporter Bridge
cd /d "%~dp0"

set "PY_EXE=C:\SteamLibrary\steamapps\common\Blender\5.3\python\bin\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"

"%PY_EXE%" face_downloader.py
pause
