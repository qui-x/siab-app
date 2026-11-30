@echo off
setlocal EnableExtensions

chcp 65001 >nul
title NotebookAI - desativar inicio automatico

>nul 2>&1 net session
if %errorlevel% neq 0 (
    echo Solicitando permissao de administrador...
    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b 0
)

echo.
echo Parando NotebookAI Agent...
schtasks /End /TN "NotebookAI-Agent" >nul 2>&1

echo Removendo tarefa NotebookAI-Agent...
schtasks /Delete /TN "NotebookAI-Agent" /F >nul 2>&1

echo Parando LibreHardwareMonitor...
schtasks /End /TN "NotebookAI-LibreHardwareMonitor" >nul 2>&1

echo Removendo tarefa LibreHardwareMonitor...
schtasks /Delete /TN "NotebookAI-LibreHardwareMonitor" /F >nul 2>&1

echo.
echo Verificando remocao...

schtasks /Query /TN "NotebookAI-Agent" >nul 2>&1
if %errorlevel% equ 0 (
    echo ERRO: tarefa NotebookAI-Agent ainda existe.
    exit /b 1
)

schtasks /Query /TN "NotebookAI-LibreHardwareMonitor" >nul 2>&1
if %errorlevel% equ 0 (
    echo ERRO: tarefa NotebookAI-LibreHardwareMonitor ainda existe.
    exit /b 1
)

echo.
echo Inicio automatico desativado com sucesso.
echo.
pause
exit /b 0