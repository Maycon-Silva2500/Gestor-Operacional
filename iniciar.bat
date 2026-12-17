@echo off
chcp 65001 >nul
title Gestor Operacional CCO — Servidor Local

echo ============================================================
echo   GESTOR OPERACIONAL CCO — APP LOCAL (WINDOWS)
echo ============================================================
echo.

cd /d "%~dp0"

REM 1. Verifica se o Python está instalado
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERRO] Python nao encontrado no PATH.
    echo Instale o Python 3.10+ em https://www.python.org/downloads/
    echo IMPORTANTE: Marque a opcao "Add Python to PATH" na instalacao.
    pause
    exit /b 1
)

REM 2. Cria ambiente virtual local (.venv) na primeira execucao
if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Criando ambiente virtual Python (.venv)...
    python -m venv .venv
)

REM 3. Instala dependencias na primeira execucao (ou se ainda nao tiver Flask)
".venv\Scripts\python.exe" -c "import flask" >nul 2>&1
if errorlevel 1 (
    echo [2/4] Instalando dependencias do requirements.txt...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\pip.exe" install -r requirements.txt
    echo.
    echo [3/4] Instalando navegador Chromium para o robo Playwright...
    ".venv\Scripts\playwright.exe" install chromium
)

REM 4. Cria .env a partir do .env.example se nao existir
if not exist ".env" (
    if exist ".env.example" (
        copy /Y ".env.example" ".env" >nul
        echo [INFO] Arquivo .env criado a partir do .env.example.
    )
)

echo.
echo [4/4] Iniciando servidor local em http://localhost:5000 ...
echo       Para encerrar o app, feche esta janela ou pressione CTRL+C.
echo.

REM Abre o navegador automaticamente apos 2 segundos
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://localhost:5000"

REM Sobe o servidor Flask
".venv\Scripts\python.exe" app.py

pause
