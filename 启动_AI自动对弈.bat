@echo off
chcp 65001>nul
cd /d "%~dp0"
start "" pythonw -m dgai.app --mode auto --start
