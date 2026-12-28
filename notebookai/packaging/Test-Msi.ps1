<#
.SYNOPSIS
  Testa o MSI do NotebookAI de acordo com a arquitetura atual do projeto.

.DESCRIPTION
  O NotebookAI atual possui um unico executavel:
    NotebookAIAgent.exe

  Modos suportados:
    --diagnostic
    --list-sensors
    --monitor
    --apps

  Este teste:
    1. localiza o MSI gerado;
    2. instala o MSI silenciosamente;
    3. verifica os arquivos instalados;
    4. executa --diagnostic;
    5. executa --apps;
    6. executa --monitor;
    7. verifica SQLite/TXT produzidos;
    8. testa --list-sensors;
    9. verifica o LibreHardwareMonitor instalado;
   10. opcionalmente testa os scripts de inicio automatico;
   11. desinstala o MSI;
   12. verifica a remocao dos arquivos do programa.

  IMPORTANTE:
    Os dados de runtime do NotebookAI nao devem ser considerados parte
    obrigatoria da remocao do programa. O teste trabalha em uma pasta
    temporaria separada para evitar contaminar os dados reais do usuario.

.PARAMETER MsiPath
  Caminho do MSI. Por padrao:
    packaging\output\NotebookAI-0.3.0-x64.msi

.PARAMETER KeepInstalled
  Nao desinstala o MSI ao final.

.PARAMETER WithLhm
  Inicia o LibreHardwareMonitor instalado e testa --list-sensors.
  Sem este parametro, --list-sensors pode retornar 2, o que e aceitavel.

.PARAMETER WithAutostart
  Testa os scripts Ativar-Inicio-Automatico.cmd e
  Desativar-Inicio-Automatico.cmd.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\packaging\Test-Msi.ps1

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\packaging\Test-Msi.ps1 -WithLhm

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\packaging\Test-Msi.ps1 -WithLhm -WithAutostart
#>

[CmdletBinding()]
param(
    [string]$MsiPath = "",
    [switch]$KeepInstalled,
    [switch]$WithLhm,
    [switch]$RequireLhmHttp,
    [switch]$WithAutostart
)

$ErrorActionPreference = "Stop"

$Repo = Split-Path -Parent $PSScriptRoot

if ([string]::IsNullOrWhiteSpace($MsiPath)) {
    $MsiPath = Join-Path $PSScriptRoot "output\NotebookAI-0.3.0-x64.msi"
}

function Step([string]$Message) {
    Write-Host ""
    Write-Host "=== $Message" -ForegroundColor Cyan
}

function Require-File([string]$Path, [string]$Description) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Arquivo nao encontrado: $Description -> $Path"
    }
}

function Require-Directory([string]$Path, [string]$Description) {
    if (-not (Test-Path -LiteralPath $Path -PathType Container)) {
        throw "Pasta nao encontrada: $Description -> $Path"
    }
}

function Invoke-Checked {
    param(
        [string]$FilePath,
        [string[]]$ArgumentList,
        [string]$Description,
        [int[]]$AllowedExitCodes = @(0)
    )

    Write-Host $Description

    & $FilePath @ArgumentList

    $code = $LASTEXITCODE

    if ($AllowedExitCodes -notcontains $code) {
        throw "$Description falhou. Codigo de saida: $code"
    }

    return $code
}

function Wait-ForFile([string]$Path, [int]$Seconds = 10) {
    for ($i = 0; $i -lt ($Seconds * 2); $i++) {
        if (Test-Path -LiteralPath $Path -PathType Leaf) {
            return $true
        }

        Start-Sleep -Milliseconds 500
    }

    return $false
}

function Stop-Lhm {
    $procs = Get-Process -Name "LibreHardwareMonitor" -ErrorAction SilentlyContinue

    foreach ($proc in $procs) {
        try {
            Stop-Process -Id $proc.Id -Force -ErrorAction Stop
        }
        catch {
            Write-Warning "Nao foi possivel encerrar LibreHardwareMonitor PID $($proc.Id): $($_.Exception.Message)"
        }
    }

    Start-Sleep -Seconds 1
}

function Get-InstalledProductCode([string]$DisplayName) {
    $paths = @(
        "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*",
        "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*"
    )

    foreach ($path in $paths) {
        $items = Get-ItemProperty $path -ErrorAction SilentlyContinue

        foreach ($item in $items) {
            if ($item.DisplayName -eq $DisplayName) {
                return $item.PSChildName
            }
        }
    }

    return $null
}

function Test-RegistryProduct {
    $code = Get-InstalledProductCode "NotebookAI"

    if ($null -eq $code) {
        throw "NotebookAI nao apareceu na lista de programas instalados."
    }

    Write-Host "Produto instalado: $code" -ForegroundColor Green

    return $code
}

Step "Pre-requisitos"

Require-File $MsiPath "MSI do NotebookAI"
$MsiPath = [System.IO.Path]::GetFullPath($MsiPath).Replace('/', '\')

Write-Host "MSI:"
Write-Host "  $MsiPath"

$msiInfo = Get-Item -LiteralPath $MsiPath

Write-Host "Tamanho:"
Write-Host "  $([math]::Round($msiInfo.Length / 1MB, 2)) MB"

Step "Verificacao de privilegios"

$currentIdentity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($currentIdentity)

if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Este teste precisa ser executado como ADMINISTRADOR."
}

Write-Host "Administrador: SIM" -ForegroundColor Green

Step "Preparando diretorios de teste"

$TestRoot = Join-Path $PSScriptRoot ".work\msi-test"

if (Test-Path -LiteralPath $TestRoot) {
    Remove-Item -LiteralPath $TestRoot -Recurse -Force
}

New-Item -ItemType Directory -Path $TestRoot -Force | Out-Null

$InstallRoot = Join-Path ${env:ProgramFiles} "NotebookAI"

$RuntimeRoot = Join-Path $TestRoot "runtime"

New-Item -ItemType Directory -Path $RuntimeRoot -Force | Out-Null

Write-Host "Teste:"
Write-Host "  $TestRoot"

Write-Host "Instalacao esperada:"
Write-Host "  $InstallRoot"

Step "Instalando MSI"

$msiexec = Join-Path $env:SystemRoot "System32\msiexec.exe"

$installArgs = @(
    "/i",
    ('"' + $MsiPath + '"'),
    "/qn",
    "/norestart",
    "/l*v",
    ('"' + (Join-Path $TestRoot "install.log") + '"')
)

$installProcess = Start-Process `
    -FilePath $msiexec `
    -ArgumentList $installArgs `
    -Wait `
    -PassThru

if ($installProcess.ExitCode -ne 0) {
    throw "Instalacao MSI falhou. Codigo: $($installProcess.ExitCode). Veja: $(Join-Path $TestRoot 'install.log')"
}

Write-Host "Instalacao MSI: OK" -ForegroundColor Green

Step "Verificando produto instalado"

$productCode = Test-RegistryProduct

Require-Directory $InstallRoot "pasta de instalacao"

$agentExe = Join-Path $InstallRoot "NotebookAIAgent.exe"

Require-File $agentExe "NotebookAIAgent.exe instalado"

$guiExe = Join-Path $InstallRoot "GUI\NotebookAI.exe"
Require-File $guiExe "NotebookAI.exe instalado"
$launcher = Join-Path $InstallRoot "scripts\Start-Background.vbs"
Require-File $launcher "inicializador em segundo plano"
$autoRun = (Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run' -Name 'NotebookAI' -ErrorAction Stop).NotebookAI
if ($autoRun -notlike '*Start-Background.vbs*') { throw 'Inicio automatico nao foi registrado pelo MSI.' }
$testGui = Start-Process -FilePath $guiExe -ArgumentList '--selftest' -Wait -PassThru
if ($testGui.ExitCode -ne 0) { throw "GUI --selftest falhou: $($testGui.ExitCode)" }
$selftestFile = Join-Path $env:APPDATA 'NotebookAI\selftest.json'
Require-File $selftestFile 'resultado do diagnostico da GUI'
$selftestResult = Get-Content -LiteralPath $selftestFile -Raw | ConvertFrom-Json
if ($selftestResult.firewall_block_8085 -ne $true) {
    throw 'A GUI nao confirmou a regra de bloqueio TCP da porta 8085.'
}

$backgroundDeadline = (Get-Date).AddSeconds(25)
do {
    $background = @(Get-Process NotebookAIAgent -ErrorAction SilentlyContinue)
    if ($background.Count) { break }
    Start-Sleep -Seconds 1
} while ((Get-Date) -lt $backgroundDeadline)
if (-not $background.Count) { throw 'Instalacao nao iniciou o Agent em segundo plano.' }
Write-Host "Agent ativo apos instalar: $($background.Count) processo(s)"
$heartbeat = Join-Path $env:APPDATA 'NotebookAI\NotebookAI_runtime\agent-status.json'
$heartbeatUntil = (Get-Date).AddSeconds(45)
$heartbeatFresh = $false
do {
    if (Test-Path $heartbeat) {
        $info = Get-Content -LiteralPath $heartbeat -Raw | ConvertFrom-Json
        if ($info.pid -in @(Get-Process NotebookAIAgent -ErrorAction SilentlyContinue).Id -and
            ((Get-Date) - (Get-Item -LiteralPath $heartbeat).LastWriteTime).TotalSeconds -lt 45) { $heartbeatFresh = $true; break }
    }
    Start-Sleep -Seconds 1
} while ((Get-Date) -lt $heartbeatUntil)
if (-not $heartbeatFresh) {
    throw 'Agent nao escreveu heartbeat na pasta canonica.'
}
Write-Host 'Heartbeat do Agent e pasta canonica: OK'


# Simula fechar a janela e reabrir o aplicativo depois de uma interrupcao da coleta.
$background | Stop-Process -Force
$launcherCheck = Start-Process -FilePath $guiExe -ArgumentList '--background-start' -PassThru
if (-not $launcherCheck.WaitForExit(15000)) {
    $launcherCheck.Kill()
    throw 'Lancador nao terminou em 15 segundos.'
}
if ($launcherCheck.ExitCode -ne 0) { throw "GUI nao reiniciou a coleta: $($launcherCheck.ExitCode)" }
Start-Sleep -Seconds 2
if (-not @(Get-Process NotebookAIAgent -ErrorAction SilentlyContinue).Count) {
    throw 'Agent parou ao sair do processo que o iniciou.'
}
Write-Host 'Agent continua ativo apos a GUI encerrar: OK'

# O supervisor deve recuperar o Agent mesmo sem reabrir a interface.
@(Get-Process NotebookAIAgent -ErrorAction SilentlyContinue) | Stop-Process -Force
$restartDeadline = (Get-Date).AddSeconds(30)
do {
    Start-Sleep -Seconds 1
    $restarted = @(Get-Process NotebookAIAgent -ErrorAction SilentlyContinue)
} while (-not $restarted.Count -and (Get-Date) -lt $restartDeadline)
if (-not $restarted.Count) { throw 'Supervisor nao reiniciou o Agent apos encerramento, sem abrir a GUI.' }
Write-Host 'Agent reiniciado em segundo plano sem abrir a janela: OK'

Write-Host "Executavel:"
Write-Host "  $agentExe" -ForegroundColor Green

Step "Verificando LibreHardwareMonitor"

$lhmRoot = Join-Path $InstallRoot "LibreHardwareMonitor"
$lhmExe = Join-Path $lhmRoot "LibreHardwareMonitor.exe"
$lhmConfig = Join-Path $lhmRoot "LibreHardwareMonitor.config"
Require-File $lhmConfig 'configuracao do LHM'
if ((Get-Content -LiteralPath $lhmConfig -Raw) -notmatch 'listenerIp" value="\+"') {
    throw 'LHM nao esta configurado para o prefixo HTTP reservado.'
}
$firewallRule = Get-NetFirewallRule -Name 'NotebookAI-LHM-Block-Remote-8085' -ErrorAction SilentlyContinue
if (-not $firewallRule -or $firewallRule.Action -ne 'Block' -or $firewallRule.Direction -ne 'Inbound') {
    throw 'Firewall nao bloqueia conexoes remotas ao LHM.'
}

if (Test-Path -LiteralPath $lhmExe -PathType Leaf) {
    Write-Host "LibreHardwareMonitor.exe: OK" -ForegroundColor Green
    $lhmDeadline = (Get-Date).AddSeconds(25)
    do {
        $lhmProcess = @(Get-Process LibreHardwareMonitor -ErrorAction SilentlyContinue)
        if ($lhmProcess.Count) { break }
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $lhmDeadline)
    if (-not $lhmProcess.Count) { throw 'LHM nao iniciou automaticamente apos instalar.' }
    $httpDeadline = (Get-Date).AddSeconds(30)
    $httpReady = $false
    $httpFailure = ''
    do {
        try {
            $answer = Invoke-WebRequest -Uri 'http://127.0.0.1:8085/data.json' -TimeoutSec 3 -UseBasicParsing -NoProxy
            $httpReady = $answer.StatusCode -eq 200 -and $answer.Content.Length -gt 0
            if (-not $httpReady) { $httpFailure = "HTTP $($answer.StatusCode), $($answer.Content.Length) bytes" }
        } catch { $httpFailure = $_.Exception.Message; Start-Sleep -Seconds 2 }
    } while (-not $httpReady -and (Get-Date) -lt $httpDeadline)
    if (-not $httpReady) {
        Write-Host "Ultima resposta: $httpFailure"
        Get-NetTCPConnection -LocalPort 8085 -ErrorAction SilentlyContinue | Format-Table -AutoSize
        & netsh http show servicestate | Select-String '8085' -Context 1,1
        if ($RequireLhmHttp) {
            throw 'LHM abriu, mas o servidor local 127.0.0.1:8085 nao respondeu.'
        }
        Write-Warning 'Servidor HTTP do LHM nao iniciou neste runner. A coleta de sensores requer validacao em sessao interativa do Windows.'
    }
}
else {
    Write-Warning "LibreHardwareMonitor.exe nao foi encontrado em:"
    Write-Warning "  $lhmExe"

    if ($WithLhm) {
        throw "O teste -WithLhm foi solicitado, mas o LibreHardwareMonitor nao foi instalado."
    }
}

Step "Teste 1/4: --diagnostic"

$diagnosticRoot = Join-Path $RuntimeRoot "diagnostic"

New-Item -ItemType Directory -Path $diagnosticRoot -Force | Out-Null

$diagnosticArgs = @(
    "--diagnostic",
    "--root",
    $diagnosticRoot
)

$diagnosticCode = Invoke-Checked `
    -FilePath $agentExe `
    -ArgumentList $diagnosticArgs `
    -Description "Executando NotebookAIAgent.exe --diagnostic" `
    -AllowedExitCodes @(0)

$diagnosticExports = Join-Path $diagnosticRoot "Exports"

if (-not (Test-Path -LiteralPath $diagnosticExports -PathType Container)) {
    Write-Warning "A pasta Exports nao foi encontrada apos --diagnostic."
}
else {
    $diagnosticFiles = @(Get-ChildItem -LiteralPath $diagnosticExports -File -ErrorAction SilentlyContinue)

    if ($diagnosticFiles.Count -eq 0) {
        Write-Warning "Nenhum relatorio de diagnostico foi encontrado."
    }
    else {
        Write-Host "Relatorio de diagnostico: OK" -ForegroundColor Green
    }
}

Step "Teste 2/4: --apps"

$appsArgs = @(
    "--apps",
    "--root",
    (Join-Path $RuntimeRoot "apps"),
    "--seconds",
    "5"
)

Invoke-Checked `
    -FilePath $agentExe `
    -ArgumentList $appsArgs `
    -Description "Executando NotebookAIAgent.exe --apps" `
    -AllowedExitCodes @(0) | Out-Null

Write-Host "Modo --apps: OK" -ForegroundColor Green

Step "Teste 3/4: --monitor"

$monitorRoot = Join-Path $RuntimeRoot "monitor"

$monitorArgs = @(
    "--monitor",
    "--root",
    $monitorRoot,
    "--minutes",
    "0.10",
    "--print-every",
    "5"
)

Invoke-Checked `
    -FilePath $agentExe `
    -ArgumentList $monitorArgs `
    -Description "Executando NotebookAIAgent.exe --monitor" `
    -AllowedExitCodes @(0) | Out-Null

$dbPath = Join-Path $monitorRoot "Data\notebookai.db"
$logsPath = Join-Path $monitorRoot "Logs"

Require-File $dbPath "SQLite gerado pelo --monitor"
Require-Directory $logsPath "Logs gerados pelo --monitor"

$txtFiles = @(Get-ChildItem -LiteralPath $logsPath -File -ErrorAction SilentlyContinue)

if ($txtFiles.Count -eq 0) {
    throw "O --monitor terminou sem produzir arquivos TXT em $logsPath"
}

Write-Host "SQLite: OK"
Write-Host "TXT: OK"

Step "Teste 4/4: --list-sensors"

if ($WithLhm) {

    Stop-Lhm

    if (-not (Test-Path -LiteralPath $lhmExe -PathType Leaf)) {
        throw "LibreHardwareMonitor.exe nao existe."
    }

    Write-Host "Iniciando LibreHardwareMonitor..."

    $lhmProcess = Start-Process `
        -FilePath $lhmExe `
        -WorkingDirectory $lhmRoot `
        -PassThru

    Write-Host "PID LHM: $($lhmProcess.Id)"

    $lhmReady = $false

    for ($i = 0; $i -lt 20; $i++) {

        Start-Sleep -Seconds 1

        try {
            $response = Invoke-WebRequest `
                -Uri "http://localhost:8085/data.json" `
                -UseBasicParsing `
                -TimeoutSec 2 `
                -ErrorAction Stop

            if ($response.StatusCode -eq 200) {
                $lhmReady = $true
                break
            }
        }
        catch {
            continue
        }
    }

    if (-not $lhmReady) {
        Write-Warning "LibreHardwareMonitor nao respondeu em http://localhost:8085/data.json"
        Write-Warning "O teste continuara para verificar o comportamento seguro do Agent."
    }
    else {
        Write-Host "HTTP do LHM: OK" -ForegroundColor Green
    }

    $sensorArgs = @(
        "--list-sensors",
        "--root",
        (Join-Path $RuntimeRoot "sensors")
    )

    $sensorCode = Invoke-Checked `
        -FilePath $agentExe `
        -ArgumentList $sensorArgs `
        -Description "Executando NotebookAIAgent.exe --list-sensors" `
        -AllowedExitCodes @(0, 2)

    if ($sensorCode -eq 2) {
        Write-Warning "--list-sensors retornou 2 mesmo com -WithLhm. O LHM nao disponibilizou sensores ao Agent."
    }
    else {
        Write-Host "--list-sensors: OK" -ForegroundColor Green
    }

    Stop-Lhm
}
else {

    $sensorArgs = @(
        "--list-sensors",
        "--root",
        (Join-Path $RuntimeRoot "sensors")
    )

    $sensorCode = Invoke-Checked `
        -FilePath $agentExe `
        -ArgumentList $sensorArgs `
        -Description "Executando NotebookAIAgent.exe --list-sensors" `
        -AllowedExitCodes @(0, 2)

    if ($sensorCode -eq 2) {
        Write-Warning "--list-sensors retornou 2: LHM nao esta sendo executado. Isso e aceitavel sem -WithLhm."
    }
    else {
        Write-Host "--list-sensors: OK" -ForegroundColor Green
    }
}

Step "Teste opcional de inicio automatico"

if ($WithAutostart) {

    $activateScript = Join-Path $InstallRoot "scripts\Ativar-Inicio-Automatico.cmd"
    $deactivateScript = Join-Path $InstallRoot "scripts\Desativar-Inicio-Automatico.cmd"
    $statusScript = Join-Path $InstallRoot "scripts\Status.cmd"

    Require-File $activateScript "Ativar-Inicio-Automatico.cmd"
    Require-File $deactivateScript "Desativar-Inicio-Automatico.cmd"
    Require-File $statusScript "Status.cmd"

    Write-Host "Ativando inicio automatico..."

    & cmd.exe /c $activateScript

    if ($LASTEXITCODE -ne 0) {
        throw "Ativar-Inicio-Automatico.cmd retornou $LASTEXITCODE"
    }

    Write-Host "Ativacao: OK" -ForegroundColor Green

    Write-Host "Consultando status..."

    & cmd.exe /c $statusScript

    if ($LASTEXITCODE -ne 0) {
        Write-Warning "Status.cmd retornou $LASTEXITCODE"
    }

    Write-Host "Desativando inicio automatico..."

    & cmd.exe /c $deactivateScript

    if ($LASTEXITCODE -ne 0) {
        throw "Desativar-Inicio-Automatico.cmd retornou $LASTEXITCODE"
    }

    Write-Host "Desativacao: OK" -ForegroundColor Green
}
else {
    Write-Host "Inicio automatico: teste ignorado (use -WithAutostart para testar)."
}

Step "Verificando atalhos"

$startMenuRoot = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\NotebookAI"

if (Test-Path -LiteralPath $startMenuRoot -PathType Container) {

    $shortcuts = @(Get-ChildItem -LiteralPath $startMenuRoot -Force -ErrorAction SilentlyContinue)

    Write-Host "Pasta do Menu Iniciar: OK"
    Write-Host "Itens encontrados: $($shortcuts.Count)"

}
else {
    Write-Warning "Pasta do Menu Iniciar nao encontrada: $startMenuRoot"
}

Step "Resumo antes da desinstalacao"

Write-Host ""
Write-Host "MSI instalado:        OK"
Write-Host "NotebookAIAgent.exe:  OK"
Write-Host "Diagnostic:           OK"
Write-Host "Apps:                 OK"
Write-Host "Monitor:              OK"
Write-Host "SQLite:               OK"
Write-Host "TXT:                  OK"
Write-Host "List sensors:         OK/esperado"
Write-Host "LHM instalado:        $((Test-Path -LiteralPath $lhmExe -PathType Leaf))"

if ($WithAutostart) {
    Write-Host "Autostart:             TESTADO"
}
else {
    Write-Host "Autostart:             NAO TESTADO"
}

if ($KeepInstalled) {

    Write-Host ""
    Write-Host "KeepInstalled solicitado." -ForegroundColor Yellow
    Write-Host "A instalacao foi mantida."

    Write-Host ""
    Write-Host "PRONTO"
    Write-Host "Produto instalado em:"
    Write-Host "  $InstallRoot"
    Write-Host ""
    Write-Host "Arquivos temporarios:"
    Write-Host "  $TestRoot"

    exit 0
}

Step "Desinstalando MSI"

Stop-Lhm

$uninstallArgs = @(
    "/x",
    $productCode,
    "/qn",
    "/norestart",
    "/l*v",
    ('"' + (Join-Path $TestRoot "uninstall.log") + '"')
)

$uninstallProcess = Start-Process `
    -FilePath $msiexec `
    -ArgumentList $uninstallArgs `
    -Wait `
    -PassThru

if ($uninstallProcess.ExitCode -ne 0) {
    throw "Desinstalacao MSI falhou. Codigo: $($uninstallProcess.ExitCode). Veja: $(Join-Path $TestRoot 'uninstall.log')"
}

Write-Host "Desinstalacao MSI: OK" -ForegroundColor Green

Step "Verificando remocao"

Start-Sleep -Seconds 2

if (Test-Path -LiteralPath $InstallRoot) {

    $remaining = @(Get-ChildItem -LiteralPath $InstallRoot -Recurse -Force -ErrorAction SilentlyContinue)

    if ($remaining.Count -gt 0) {
        Write-Warning "A pasta de instalacao ainda possui $($remaining.Count) item(ns)."

        $remaining |
            Select-Object -First 20 FullName |
            Format-Table -AutoSize
    }
    else {
        Write-Host "Pasta de instalacao vazia." -ForegroundColor Green
    }

}
else {
    Write-Host "Pasta de instalacao removida: OK" -ForegroundColor Green
}

$remainingProduct = Get-InstalledProductCode "NotebookAI"

if ($null -ne $remainingProduct) {
    throw "NotebookAI ainda aparece como instalado: $remainingProduct"
}

if (Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run' -Name 'NotebookAI' -ErrorAction SilentlyContinue) {
    throw 'Inicio automatico permanece apos desinstalacao.'
}
if (Get-NetFirewallRule -Name 'NotebookAI-LHM-Block-Remote-8085' -ErrorAction SilentlyContinue) {
    throw 'Regra de firewall do LHM permanece apos desinstalacao.'
}

Write-Host "Registro de produto removido: OK" -ForegroundColor Green

Step "Resultado final"

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host " TESTE DO MSI CONCLUIDO COM SUCESSO" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "MSI:"
Write-Host "  $MsiPath"
Write-Host ""
Write-Host "Logs:"
Write-Host "  $TestRoot"
Write-Host ""
Write-Host "Runtime temporario:"
Write-Host "  $RuntimeRoot"
Write-Host ""

exit 0
