@echo off
title Gestor Operacional CCO - Servidor Local

echo ============================================================
echo   GESTOR OPERACIONAL CCO - APP LOCAL - WINDOWS
echo ============================================================
echo.

REM Usa pushd para suportar tanto pastas locais quanto pastas de rede UNC (\\192.168.x.x\...)
REM sem precisar de permissao de Administrador.
pushd "%~dp0"
if errorlevel 1 (
    echo [ERRO] Nao foi possivel acessar a pasta do projeto.
    pause
    exit /b 1
)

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
echo.
popd
pause
exit /b 1

:python_ok
echo [OK] Python detectado: %PY_CMD%
%PY_CMD% --version
echo [OK] Pasta do projeto: %CD%
echo.

REM 2. Cria o ambiente virtual na pasta do usuario (%LOCALAPPDATA%) - sem precisar de Admin
REM    e muito mais rapido quando o projeto esta em pasta de rede.
set "VENV_DIR=%LOCALAPPDATA%\GestorOperacionalCCO\venv"
if exist "%VENV_DIR%\Scripts\python.exe" goto :check_deps

echo [1/4] Criando ambiente virtual local do usuario...
if not exist "%LOCALAPPDATA%\GestorOperacionalCCO" mkdir "%LOCALAPPDATA%\GestorOperacionalCCO"
%PY_CMD% -m venv "%VENV_DIR%"
if errorlevel 1 (
    echo [ERRO] Falha ao criar ambiente virtual em %VENV_DIR%.
    popd
    pause
    exit /b 1
)

:check_deps
REM 3. Instala dependencias na primeira execucao
"%VENV_DIR%\Scripts\python.exe" -c "import flask, dotenv" >nul 2>&1
if not errorlevel 1 goto :check_env

echo [2/4] Instalando Flask e python-dotenv...
"%VENV_DIR%\Scripts\python.exe" -m pip install --upgrade pip
"%VENV_DIR%\Scripts\python.exe" -m pip install Flask python-dotenv
if errorlevel 1 (
    echo [ERRO] Falha ao instalar Flask/python-dotenv. Verifique sua internet ou proxy da empresa.
    popd
    pause
    exit /b 1
)

echo.
echo [3/4] Instalando Playwright para automacao RPA...
"%VENV_DIR%\Scripts\python.exe" -m pip install playwright
if errorlevel 1 goto :playwright_warn
echo Baixando navegador Chromium para o robo Playwright...
"%VENV_DIR%\Scripts\playwright.exe" install chromium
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
"%VENV_DIR%\Scripts\python.exe" app.py

echo.
echo [INFO] Servidor encerrado.
popd
pause
