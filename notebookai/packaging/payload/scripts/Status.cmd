@echo off
setlocal EnableExtensions

chcp 65001 >nul
title NotebookAI - status

for %%I in ("%~dp0..") do set "APP=%%~fI"

echo.
echo ==========================================
echo          NotebookAI - STATUS
echo ==========================================
echo.

echo [TAREFAS]
echo.

schtasks /Query /TN "NotebookAI-Agent" /FO LIST 2>nul
if errorlevel 1 (
    echo NotebookAI-Agent: NAO REGISTRADA
) else (
    echo NotebookAI-Agent: REGISTRADA
)

echo.

schtasks /Query /TN "NotebookAI-LibreHardwareMonitor" /FO LIST 2>nul
if errorlevel 1 (
    echo NotebookAI-LibreHardwareMonitor: NAO REGISTRADA
) else (
    echo NotebookAI-LibreHardwareMonitor: REGISTRADA
)

echo.
echo [PROCESSOS]
echo.

tasklist /FI "IMAGENAME eq NotebookAIAgent.exe" | find /I "NotebookAIAgent.exe" >nul
if errorlevel 1 (
    echo NotebookAIAgent.exe: NAO ESTA EXECUTANDO
) else (
    echo NotebookAIAgent.exe: EXECUTANDO
)

tasklist /FI "IMAGENAME eq LibreHardwareMonitor.exe" | find /I "LibreHardwareMonitor.exe" >nul
if errorlevel 1 (
    echo LibreHardwareMonitor.exe: NAO ESTA EXECUTANDO
) else (
    echo LibreHardwareMonitor.exe: EXECUTANDO
)

echo.
echo [INSTALACAO]
echo.

if exist "%APP%\NotebookAIAgent.exe" (
    echo Executavel: OK
) else (
    echo Executavel: AUSENTE
)

if exist "%APP%\LibreHardwareMonitor\LibreHardwareMonitor.exe" (
    echo LibreHardwareMonitor: OK
) else (
    echo LibreHardwareMonitor: AUSENTE
)

echo.
echo ==========================================
echo.
pause
exit /b 0