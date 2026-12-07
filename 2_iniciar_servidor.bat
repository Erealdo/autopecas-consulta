@echo off
chcp 65001 >nul
cd /d "%~dp0"
title SERVIDOR - AutoPecas
python servidor\servidor.py
pause
