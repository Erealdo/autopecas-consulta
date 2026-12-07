@echo off
chcp 65001 >nul
cd /d "%~dp0"
title CLIENTE - AutoPecas
python cliente\cliente.py
pause
