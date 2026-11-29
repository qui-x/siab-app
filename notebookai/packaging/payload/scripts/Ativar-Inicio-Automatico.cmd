@echo off
setlocal EnableExtensions

chcp 65001 >nul
title NotebookAI - ativar inicio automatico

>nul 2>&1 net session
if %errorlevel% neq 0 (
    echo Solicitando permissao de administrador...
    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b 0
)

for %%I in ("%~dp0..") do set "APP=%%~fI"
set "AGENT=%APP%\NotebookAIAgent.exe"
set "LAUNCHER=%APP%\scripts\Start-Agent-Hidden.vbs"
set "LHM=%APP%\LibreHardwareMonitor\LibreHardwareMonitor.exe"

if not exist "%AGENT%" (
    echo ERRO: NotebookAIAgent.exe nao encontrado.
    exit /b 1
)

if not exist "%LAUNCHER%" (
    echo ERRO: Start-Agent-Hidden.vbs nao encontrado.
    exit /b 1
)

echo.
echo Criando tarefa do NotebookAI Agent...

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='Stop';" ^
  "$action=New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo ""' + '%LAUNCHER%' + '""');" ^
  "$trigger=New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME;" ^
  "$principal=New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest;" ^
  "$settings=New-ScheduledTaskSettingsSet -Hidden -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero);" ^
  "Register-ScheduledTask -TaskName 'NotebookAI-Agent' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null"

if errorlevel 1 (
    echo ERRO: nao foi possivel criar a tarefa NotebookAI-Agent.
    exit /b 1
)

echo Agent: tarefa criada.

if exist "%LHM%" (
    echo.
    echo Criando tarefa do LibreHardwareMonitor...

    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
      "$ErrorActionPreference='Stop';" ^
      "$action=New-ScheduledTaskAction -Execute '%LHM%';" ^
      "$trigger=New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME;" ^
      "$principal=New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest;" ^
      "$settings=New-ScheduledTaskSettingsSet -Hidden -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero);" ^
      "Register-ScheduledTask -TaskName 'NotebookAI-LibreHardwareMonitor' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null"

    if errorlevel 1 (
        echo ERRO: nao foi possivel criar a tarefa do LibreHardwareMonitor.
        exit /b 1
    )

    echo LHM: tarefa criada.
) else (
    echo AVISO: LibreHardwareMonitor.exe nao encontrado.
)

echo.
echo Verificando tarefas...
schtasks /Query /TN "NotebookAI-Agent" >nul 2>&1
if errorlevel 1 (
    echo ERRO: NotebookAI-Agent nao foi registrada.
    exit /b 1
)

schtasks /Query /TN "NotebookAI-LibreHardwareMonitor" >nul 2>&1
if errorlevel 1 (
    echo AVISO: tarefa do LHM nao encontrada.
) else (
    echo LHM: tarefa registrada.
)

echo.
echo Inicio automatico configurado com sucesso.
echo.
pause
exit /b 0