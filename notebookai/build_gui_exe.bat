@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo ================================================================
echo  NotebookAI - compilar a interface (NotebookAI.exe) para teste
echo ================================================================
where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher "py" nao encontrado. Instale o Python 3.12 em python.org marcando "py launcher".
  goto :falha
)
if not exist ".venv-gui\Scripts\activate.bat" (
  echo [1/4] Criando ambiente virtual .venv-gui ...
  py -3.12 -m venv .venv-gui 2>nul || py -3 -m venv .venv-gui || goto :falha
)
call ".venv-gui\Scripts\activate.bat" || goto :falha
echo [2/4] Instalando dependencias ...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt -r requirements-gui.txt pyinstaller || goto :falha
echo [3/4] Compilando com PyInstaller (pode levar alguns minutos) ...
python -m PyInstaller --noconfirm --clean NotebookAIGui.spec || goto :falha
echo [4/4] Verificando o pacote (selftest) ...
start /wait "" "dist\NotebookAI\NotebookAI.exe" --selftest
set RC=%ERRORLEVEL%
if exist "%APPDATA%\NotebookAI\selftest.json" type "%APPDATA%\NotebookAI\selftest.json"
echo.
if "%RC%"=="0" (
  echo RESULTADO: pacote OK. Execute dist\NotebookAI\NotebookAI.exe para testar.
) else (
  echo RESULTADO: o selftest falhou ^(codigo %RC%^). Envie o JSON acima. Codigo 4 = falta o WebView2 Runtime.
)
echo.
echo Para testar com o Agent: abra o LibreHardwareMonitor como administrador e inicie o Agent antes da interface.
pause
exit /b %RC%
:falha
echo.
echo FALHOU. Veja a mensagem acima.
pause
exit /b 1
