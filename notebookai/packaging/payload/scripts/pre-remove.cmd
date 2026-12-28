@echo off
setlocal EnableExtensions

rem Chamado pelo MSI antes da remocao dos arquivos.

echo Parando tarefas do NotebookAI...

schtasks /End /TN "NotebookAI-Agent" >nul 2>&1
schtasks /End /TN "NotebookAI-LibreHardwareMonitor" >nul 2>&1

if /i "%~1"=="full" (
    echo Removendo tarefas do NotebookAI...

    schtasks /Delete /TN "NotebookAI-Agent" /F >nul 2>&1
    schtasks /Delete /TN "NotebookAI-LibreHardwareMonitor" /F >nul 2>&1
)

rem Aguarda os processos encerrarem.
ping -n 4 127.0.0.1 >nul

rem Encerra somente o supervisor desta instalacao para trocar seu codigo no upgrade.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
  "$scriptPath=[System.IO.Path]::GetFullPath('%~dp0Start-Background.vbs');" ^
  "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'wscript.exe' -and $_.CommandLine -and $_.CommandLine.IndexOf($scriptPath,[StringComparison]::OrdinalIgnoreCase) -ge 0 } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" ^
  >nul 2>&1

rem Garante que processos iniciados a partir da pasta instalada sejam encerrados.
set "APPDIR=%~dp0.."

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
  "$root=[System.IO.Path]::GetFullPath('%APPDIR%');" ^
  "Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($root, [StringComparison]::OrdinalIgnoreCase) } | Stop-Process -Force -ErrorAction SilentlyContinue" ^
  >nul 2>&1

if /i "%~1"=="full" (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Configure-Lhm.ps1" -Action remove >nul 2>&1
)

exit /b 0
