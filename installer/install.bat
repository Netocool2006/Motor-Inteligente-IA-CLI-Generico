@echo off
REM ─────────────────────────────────────────────────────────────────────────────
REM  Motor_Inteligente_IA — Instalador (Windows)
REM  Doble clic o ejecutar como Administrador para instalar Ollama correctamente.
REM ─────────────────────────────────────────────────────────────────────────────
title Motor Inteligente IA — Instalador
cd /d "%~dp0"

echo.
echo  Motor Inteligente IA
echo  Verificando bundle...
echo.

if not exist "assets\" (
    echo [ERROR] Carpeta "assets" no encontrada.
    echo Ejecuta build.py en una maquina con internet para preparar el bundle.
    pause & exit /b 1
)
if not exist "assets\python\python-embed-win.zip" (
    echo [ERROR] Python embeddable no encontrado en assets\python\
    echo Ejecuta: python build.py
    pause & exit /b 1
)
if not exist "assets\project\motor\" (
    echo [ERROR] Motor_Inteligente_IA no encontrado en assets\project\motor\
    echo Ejecuta: python build.py
    pause & exit /b 1
)

echo  Bundle verificado. Iniciando instalador grafico...
echo.

powershell.exe -ExecutionPolicy Bypass -NonInteractive -File "%~dp0install.ps1"

if %errorlevel% neq 0 (
    echo.
    echo [!] El instalador termino con codigo: %errorlevel%
    pause
)
exit /b %errorlevel%
