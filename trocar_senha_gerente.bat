@echo off
chcp 65001 >nul
cd /d "%~dp0"
python seguranca\definir_senha.py
pause
