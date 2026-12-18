@echo off
cd /d C:\voice-assistant
title Jarvis Assistant
venv\Scripts\python.exe voicechat.py
echo.
echo Assistant stopped. Press any key to close.
pause >nul