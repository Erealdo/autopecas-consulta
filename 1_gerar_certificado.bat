@echo off
chcp 65001 >nul
cd /d "%~dp0"
python seguranca\gerar_certificado.py
pause
