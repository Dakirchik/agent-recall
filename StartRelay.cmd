@echo off
cd /d "%~dp0"
py -3 -B -X utf8 -m agent_recall
if errorlevel 1 pause
