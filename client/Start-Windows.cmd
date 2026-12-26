@echo off
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0VoiceLink-Windows.ps1"
if errorlevel 1 pause
