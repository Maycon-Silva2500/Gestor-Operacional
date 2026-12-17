@echo off
title Gestor Operacional CCO - Servidor Local

echo ============================================================
echo   GESTOR OPERACIONAL CCO - APP LOCAL (WINDOWS)
echo ============================================================
echo.

cd /d "%~dp0"

REM 1. Detecta Python (python ou py)
set "PY_CMD="
where python >nul 2>&1
if %errorlevel%==0 (
    python --version >nul 2>&1
    if %errorlevel%==0 set "PY_CMD=python"
)
if "%PY_CMD%"=="" (
    where py >nul 2>&1
    if %errorlevel%==0 (
        py --version >nul 2>&1
        if %errorlevel%==0 set "PY_CMD=py"
    )
)

if "%PY_CMD%"=="" (
    echo [ERRO] Python nao encontrado no Windows.
    echo Instale o Python 3.10+ em https://www.python.org/downloads/
    echo IMPORTANTE: Marque a opcao "Add Python to PATH" durante a instalacao.
    echo.
    pause
    exit /b 1
)

echo [OK] Python detectado: %PY_CMD%
%PY_CMD% --version
echo.

REM 2. Cria ambiente virtual local (.venv) na primeira execucao
if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Criando ambiente virtual Python (.venv)...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ERRO] Falha ao criar ambiente virtual .venv.
        pause
        exit /b 1
    )
)

REM 3. Instala dependencias basicas (Flask e python-dotenv)
".venv\Scripts\python.exe" -c "import flask, dotenv" >nul 2>&1
if errorlevel 1 (
    echo [2/4] Instalando Flask e python-dotenv...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install Flask python-dotenv
    if errorlevel 1 (
        echo [ERRO] Falha ao instalar Flask/python-dotenv. Verifique sua conexao com a internet.
        pause
        exit /b 1
    )
    echo.
    echo [3/4] Instalando Playwright (automacao RPA)...
    ".venv\Scripts\python.exe" -m pip install playwright
    if not errorlevel 1 (
        echo Baixando navegador Chromium para o robo Playwright...
        ".venv\Scripts\playwright.exe" install chromium
    ) else (
        echo [AVISO] Nao foi possivel instalar o Playwright agora. O app funcionara normalmente em Modo Mock.
    )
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

REM Abre o navegador automaticamente apos 3 segundos
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://localhost:5000"

REM Sobe o servidor Flask
".venv\Scripts\python.exe" app.py

echo.
echo [INFO] Servidor encerrado.
pause
