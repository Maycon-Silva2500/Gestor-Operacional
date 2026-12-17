@echo off
title Gestor Operacional CCO - Servidor Local
cd /d "%~dp0"

echo ============================================================
echo   GESTOR OPERACIONAL CCO - APP LOCAL - WINDOWS
echo ============================================================
echo.

REM 1. Detecta Python instalado (python ou py)
set "PY_CMD="
python --version >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=python"
    goto :python_ok
)

py --version >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=py"
    goto :python_ok
)

echo [ERRO] Python nao encontrado no Windows.
echo Instale o Python 3.10+ em https://www.python.org/downloads/
echo IMPORTANTE: Marque a opcao "Add Python to PATH" na instalacao.
echo.
pause
exit /b 1

:python_ok
echo [OK] Python detectado: %PY_CMD%
%PY_CMD% --version
echo.

REM 2. Cria ambiente virtual local .venv na primeira execucao
if exist ".venv\Scripts\python.exe" goto :check_deps
echo [1/4] Criando ambiente virtual Python .venv...
%PY_CMD% -m venv .venv
if errorlevel 1 (
    echo [ERRO] Falha ao criar ambiente virtual .venv.
    pause
    exit /b 1
)

:check_deps
REM 3. Instala dependencias na primeira execucao
".venv\Scripts\python.exe" -c "import flask, dotenv" >nul 2>&1
if not errorlevel 1 goto :check_env

echo [2/4] Instalando Flask e python-dotenv...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install Flask python-dotenv
if errorlevel 1 (
    echo [ERRO] Falha ao instalar Flask/python-dotenv. Verifique sua internet.
    pause
    exit /b 1
)

echo.
echo [3/4] Instalando Playwright para automacao RPA...
".venv\Scripts\python.exe" -m pip install playwright
if errorlevel 1 goto :playwright_warn
echo Baixando navegador Chromium para o robo Playwright...
".venv\Scripts\playwright.exe" install chromium
goto :check_env

:playwright_warn
echo [AVISO] Playwright nao foi instalado agora. O app funcionara em Modo Mock.

:check_env
REM 4. Cria .env a partir do .env.example se nao existir
if exist ".env" goto :start_app
if exist ".env.example" copy /Y ".env.example" ".env" >nul

:start_app
echo.
echo [4/4] Iniciando servidor local em http://localhost:5000 ...
echo       Para encerrar o app, feche esta janela ou pressione CTRL+C.
echo.

start "" cmd /c "timeout /t 3 /nobreak >nul && start http://localhost:5000"
".venv\Scripts\python.exe" app.py

echo.
echo [INFO] Servidor encerrado.
pause
