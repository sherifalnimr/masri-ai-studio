@echo off
title Masri AI Studio
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0app"
echo Starting Masri AI Studio. Your browser will open in a few seconds.
echo Keep this window open while you use the app. Close it to stop.
"%~dp0env\Scripts\python.exe" -X faulthandler app.py
if errorlevel 1 (
  echo.
  echo The app stopped with an error. The details are above, and in the logs folder:
  echo %LOCALAPPDATA%\MasriAIStudio\logs
  pause
)
