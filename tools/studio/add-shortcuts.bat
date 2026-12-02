@echo off
rem Double-click once to add Drayspo Studio to your Desktop and Start menu.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0add-shortcuts.ps1" > "%~dp0shortcut-report.txt" 2>&1
