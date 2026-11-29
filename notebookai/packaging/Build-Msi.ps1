<#
.SYNOPSIS
  Gera o instalador MSI do NotebookAI usando PyInstaller + WiX Toolset v5.

.DESCRIPTION
  Empacota o projeto atual:
    NotebookAIAgent.py -> NotebookAIAgent.exe

  Modos reais suportados pelo Agent:
    --diagnostic
    --list-sensors
    --monitor
    --apps
#>

[CmdletBinding()]
param(
    [ValidatePattern('^\d+\.\d+\.\d+$')]
    [string]$Version = '0.3.0',

    [string]$LhmVersion = 'v0.9.6',

    [string]$LhmZip,

    [switch]$SkipLhm,

    [switch]$RunTests,

    [switch]$SkipSmoke,

    [switch]$Clean
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$Pkg      = $PSScriptRoot
$Proj     = Split-Path -Parent $Pkg
$Work     = Join-Path $Pkg '.work'
$Venv     = Join-Path $Work 'venv'
$PyiDist  = Join-Path $Work 'pyi-dist'
$PyiWork  = Join-Path $Work 'pyi-build'
$Stage    = Join-Path $Work 'stage'
$OutDir   = Join-Path $Pkg 'output'
$Msi      = Join-Path $OutDir "NotebookAI-$Version-x64.msi"
$WixVer   = '5.0.2'

function Step([string]$m) {
    Write-Host "`n=== $m" -ForegroundColor Cyan
}

function Run-Native([string]$Exe, [string[]]$ArgList) {
    & $Exe @ArgList
    if ($LASTEXITCODE -ne 0) {
        throw "Falhou (codigo $LASTEXITCODE): $Exe $($ArgList -join ' ')"
    }
}

function Find-Python {
    $tries = @()

    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in '3.12', '3.13', '3.11') {
            $tries += , @('py', "-$v")
        }
    }

    if (Get-Command python -ErrorAction SilentlyContinue) {
        $tries += , @('python')
    }

    foreach ($t in $tries) {
        $exe = $t[0]
        $pre = @($t | Select-Object -Skip 1)

        $old = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'

        $info = & $exe @pre -c "import sys,struct,tkinter;print(sys.version_info[0],sys.version_info[1],struct.calcsize('P')*8)" 2>$null

        $ok = ($LASTEXITCODE -eq 0)

        $ErrorActionPreference = $old

        if (-not $ok -or -not $info) {
            continue
        }

        $p = "$info".Trim().Split(' ')

        if (
            [int]$p[0] -eq 3 -and
            [int]$p[1] -ge 11 -and
            [int]$p[1] -le 13 -and
            [int]$p[2] -eq 64
        ) {
            return , (@($exe) + $pre)
        }
    }

    throw 'Python 3.11-3.13 de 64 bits COM tkinter nao encontrado.'
}

# ----------------------------------------------------------------------
# 0. PRE-REQUISITOS
# ----------------------------------------------------------------------

Step 'Pre-requisitos'

if ($Clean -and (Test-Path $Work)) {
    Remove-Item $Work -Recurse -Force
}

New-Item -ItemType Directory -Force $Work | Out-Null

$requiredProjectFiles = @(
    'NotebookAIAgent.py',
    'NotebookAI.py',
    'NotebookAIGui.spec',
    'requirements-gui.txt',
    'agent\cli.py',
    'agent\pipeline.py',
    'requirements.txt'
)

foreach ($f in $requiredProjectFiles) {
    $path = Join-Path $Proj $f

    if (-not (Test-Path $path)) {
        throw "Arquivo obrigatorio nao encontrado: $path"
    }
}

$py = Find-Python

Write-Host "Python: $($py -join ' ')"

if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) {
    throw '.NET SDK nao encontrado. Instale o .NET SDK 8.'
}

# ----------------------------------------------------------------------
# 1. VENV + DEPENDENCIAS DE BUILD
# ----------------------------------------------------------------------

Step 'Ambiente Python isolado (venv) com versoes fixas'

$VPy = Join-Path $Venv 'Scripts\python.exe'

if (-not (Test-Path $VPy)) {
    Run-Native $py[0] (
        @($py | Select-Object -Skip 1) +
        @('-m', 'venv', $Venv)
    )
}

Run-Native $VPy @(
    '-m',
    'pip',
    'install',
    '-r',
    "$Pkg\requirements-build.txt",
    '-c',
    "$Pkg\constraints-build.txt"
)

$env:PYTHONDONTWRITEBYTECODE = '1'

# ----------------------------------------------------------------------
# 2. TESTES DO PROJETO
# ----------------------------------------------------------------------

if ($RunTests) {

    Step 'Testes do projeto a partir do codigo-fonte'

    $candidateTests = @(
        'test_logic.py',
        'test_lhm.py',
        'test_lhm_tree.py',
        'test_lhm_poller.py',
        'test_lhm_pipeline.py'
    )

    $bad = @()

    foreach ($testFile in $candidateTests) {

        $testPath = Join-Path $Proj "tests\$testFile"

        if (-not (Test-Path $testPath)) {
            Write-Host "IGNORADO $testFile (arquivo nao existe)" -ForegroundColor DarkYellow
            continue
        }

        $log = Join-Path $Work "$testFile.log"

        $p = Start-Process `
            -FilePath $VPy `
            -ArgumentList @($testPath) `
            -WorkingDirectory $Proj `
            -Wait `
            -PassThru `
            -NoNewWindow `
            -RedirectStandardOutput $log `
            -RedirectStandardError "$log.err"

        if ($p.ExitCode -eq 0) {
            Write-Host "PASSOU  $testFile" -ForegroundColor Green
        }
        else {
            Write-Host "FALHOU  $testFile  (veja $log)" -ForegroundColor Yellow
            $bad += $testFile
        }
    }

    if ($bad.Count) {
        Write-Warning "Alguns testes falharam: $($bad -join ', ')"
    }
}

# ----------------------------------------------------------------------
# 3. PYINSTALLER
# ----------------------------------------------------------------------

Step 'PyInstaller: NotebookAIAgent.exe'

if (Test-Path $PyiDist) {
    Remove-Item $PyiDist -Recurse -Force
}

if (Test-Path $PyiWork) {
    Remove-Item $PyiWork -Recurse -Force
}

New-Item -ItemType Directory -Force $PyiDist | Out-Null
New-Item -ItemType Directory -Force $PyiWork | Out-Null

Push-Location $Proj

try {

    Run-Native $VPy @(
        '-m',
        'PyInstaller',
        '--noconfirm',
        '--clean',
        '--onedir',
        '--name',
        'NotebookAIAgent',
        '--distpath',
        $PyiDist,
        '--workpath',
        $PyiWork,
        'NotebookAIAgent.py'
    )

}
finally {
    Pop-Location
}

$AppDist = Join-Path $PyiDist 'NotebookAIAgent'
$AgentExe = Join-Path $AppDist 'NotebookAIAgent.exe'

if (-not (Test-Path $AgentExe)) {
    throw "PyInstaller nao gerou NotebookAIAgent.exe em $AppDist"
}

Write-Host "Executavel gerado:"
Write-Host "  $AgentExe"

Step 'PyInstaller: NotebookAI.exe (interface grafica)'
Push-Location $Proj
try {
    Run-Native $VPy @('-m', 'PyInstaller', '--noconfirm', '--distpath', $PyiDist,
        '--workpath', $PyiWork, 'NotebookAIGui.spec')
} finally {
    Pop-Location
}
$GuiDist = Join-Path $PyiDist 'NotebookAI'
$GuiExe = Join-Path $GuiDist 'NotebookAI.exe'
if (-not (Test-Path $GuiExe)) { throw "Interface nao gerada: $GuiExe" }

# ----------------------------------------------------------------------
# 4. SMOKE TEST
# ----------------------------------------------------------------------

if (-not $SkipSmoke) {

    Step 'Smoke test do executavel congelado'

    $smokeRoot = Join-Path $Work 'smoke-runtime'

    if (Test-Path $smokeRoot) {
        Remove-Item $smokeRoot -Recurse -Force
    }

    New-Item -ItemType Directory -Force $smokeRoot | Out-Null

    Write-Host 'Teste 1/3: --diagnostic'

    & $AgentExe '--diagnostic' '--root' $smokeRoot

    if ($LASTEXITCODE -ne 0) {
        throw "Smoke test --diagnostic falhou (codigo $LASTEXITCODE)."
    }

    Write-Host 'Teste 2/3: --list-sensors'

    & $AgentExe '--list-sensors' '--root' $smokeRoot

   if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 2) {
    throw "Smoke test --list-sensors falhou (codigo $LASTEXITCODE)."
}

if ($LASTEXITCODE -eq 2) {
    Write-Warning 'Smoke test --list-sensors retornou 2: LibreHardwareMonitor ainda nao esta em execucao. Isso e aceitavel nesta etapa do build.'
}

    Write-Host 'Teste 3/3: --monitor por 1 minuto'

    & $AgentExe '--monitor' '--minutes' '1' '--print-every' '30' '--root' $smokeRoot

    if ($LASTEXITCODE -ne 0) {
        throw "Smoke test --monitor falhou (codigo $LASTEXITCODE)."
    }

    $db = Join-Path $smokeRoot 'Data\notebookai.db'

    if (-not (Test-Path $db)) {
        throw "Smoke test: SQLite nao foi criado: $db"
    }

    $logs = @(Get-ChildItem (Join-Path $smokeRoot 'Logs') -Filter '*.txt' -ErrorAction SilentlyContinue)

    if ($logs.Count -eq 0) {
        throw "Smoke test: nenhum TXT encontrado em $smokeRoot\Logs"
    }

    Write-Host 'Smoke test OK.' -ForegroundColor Green
}

# ----------------------------------------------------------------------
# 5. STAGE
# ----------------------------------------------------------------------

Step 'Montando a pasta de instalacao (stage)'

if (Test-Path $Stage) {
    Remove-Item $Stage -Recurse -Force
}

New-Item -ItemType Directory $Stage | Out-Null

Copy-Item "$AppDist\*" $Stage -Recurse -Force
Copy-Item $GuiDist (Join-Path $Stage 'GUI') -Recurse -Force

$scriptDir = Join-Path $Pkg 'payload\scripts'

if (-not (Test-Path $scriptDir)) {
    throw "Pasta de scripts nao encontrada: $scriptDir"
}

Copy-Item $scriptDir (Join-Path $Stage 'scripts') -Recurse -Force

$thirdParty = Join-Path $Pkg 'THIRD-PARTY-NOTICES.txt'

if (-not (Test-Path $thirdParty)) {
    throw "Arquivo nao encontrado: $thirdParty"
}

Copy-Item $thirdParty $Stage -Force

# ----------------------------------------------------------------------
# 5B. LIBREHARDWAREMONITOR
# ----------------------------------------------------------------------

if (-not $SkipLhm) {

    Step "LibreHardwareMonitor $LhmVersion"

    $zip = $LhmZip

    if (-not $zip) {

        $zip = Join-Path $Work "LibreHardwareMonitor-$LhmVersion.zip"

        if (-not (Test-Path $zip)) {

            $url = "https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases/download/$LhmVersion/LibreHardwareMonitor.zip"

            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

            try {
                Invoke-WebRequest `
                    -Uri $url `
                    -OutFile $zip `
                    -UseBasicParsing
            }
            catch {
                throw @"
Nao consegui baixar:

$url

Baixe manualmente o LibreHardwareMonitor $LhmVersion e execute novamente com:

-LhmZip <caminho-do-zip>

Erro:
$($_.Exception.Message)
"@
            }
        }
    }

    if (-not (Test-Path $zip)) {
        throw "Zip do LHM nao encontrado: $zip"
    }

    $hash = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()

    $pinFile = Join-Path $Pkg 'lhm.sha256'
    $pinned = ''

    if (Test-Path $pinFile) {

        $tok = @(
            [IO.File]::ReadAllText($pinFile).Trim() -split '\s+'
        )

        if ($tok.Count -ge 2 -and $tok[0] -eq $LhmVersion) {
            $pinned = $tok[1].ToLower()
        }
    }

    if ($pinned) {

        if ($pinned -ne $hash) {
            throw @"
SHA256 do LHM nao confere com packaging\lhm.sha256

Esperado:
$pinned

Obtido:
$hash
"@
        }

        Write-Host "SHA256 do LHM confere com o pin ($hash)"

    }
    else {

        Set-Content `
            -Path $pinFile `
            -Value "$LhmVersion $hash" `
            -Encoding ascii

        Write-Warning "Primeira vez para ${LhmVersion}: gravei o SHA256 ($hash) em packaging\lhm.sha256."
    }

    $ex = Join-Path $Work 'lhm-extract'

    if (Test-Path $ex) {
        Remove-Item $ex -Recurse -Force
    }

    Expand-Archive -Path $zip -DestinationPath $ex -Force

    $lhmExe = Get-ChildItem `
        $ex `
        -Recurse `
        -Filter 'LibreHardwareMonitor.exe' |
        Select-Object -First 1

    if (-not $lhmExe) {
        throw 'LibreHardwareMonitor.exe nao encontrado dentro do zip.'
    }

    $dst = Join-Path $Stage 'LibreHardwareMonitor'

    New-Item -ItemType Directory $dst | Out-Null

    Copy-Item `
        "$($lhmExe.DirectoryName)\*" `
        $dst `
        -Recurse `
        -Force

    $lhmConfig = Join-Path $Pkg 'LibreHardwareMonitor.config'

    if (-not (Test-Path $lhmConfig)) {
        throw "Configuracao do LHM nao encontrada: $lhmConfig"
    }

    Copy-Item `
        $lhmConfig `
        (Join-Path $dst 'LibreHardwareMonitor.config') `
        -Force

}
else {

    Write-Warning 'LibreHardwareMonitor NAO sera empacotado (-SkipLhm).'
}

# ----------------------------------------------------------------------
# 6. WIX
# ----------------------------------------------------------------------

Step "WiX Toolset $WixVer"

$wixExe = Join-Path $env:USERPROFILE '.dotnet\tools\wix.exe'

$curWix = ''

if (Test-Path $wixExe) {
    $curWix = (& $wixExe --version) -join ''
}

if (-not $curWix.StartsWith($WixVer)) {

    if (Test-Path $wixExe) {
        Run-Native 'dotnet' @(
            'tool',
            'uninstall',
            '--global',
            'wix'
        )
    }

    Run-Native 'dotnet' @(
        'tool',
        'install',
        '--global',
        'wix',
        '--version',
        $WixVer
    )
}

$exts = (& $wixExe extension list -g) -join "`n"

if ($exts -notmatch 'WixToolset\.UI\.wixext') {

    Run-Native $wixExe @(
        'extension',
        'add',
        '-g',
        "WixToolset.UI.wixext/$WixVer"
    )
}

# ----------------------------------------------------------------------
# 7. GERAR MSI
# ----------------------------------------------------------------------

Step "Gerando o MSI: $Msi"

New-Item -ItemType Directory -Force $OutDir | Out-Null

if (Test-Path $Msi) {
    Remove-Item $Msi -Force
}

$common = @(
    'build',
    '-arch',
    'x64',
    '-ext',
    'WixToolset.UI.wixext',
    '-d',
    "StageDir=$Stage",
    '-d',
    "PackagingDir=$Pkg",
    '-d',
    "Version=$Version",
    '-o',
    $Msi,
    "$Pkg\NotebookAI.wxs"
)

& $wixExe @common '-culture' 'pt-BR'

if ($LASTEXITCODE -ne 0) {

    Write-Warning 'Falhou com -culture pt-BR; tentando cultura padrao.'

    Run-Native $wixExe $common
}

# ----------------------------------------------------------------------
# 8. VALIDACAO
# ----------------------------------------------------------------------

Step 'Validacao ICE do MSI (avisos nao abortam)'

& $wixExe msi validate $Msi

if ($LASTEXITCODE -ne 0) {
    Write-Warning 'wix msi validate reportou avisos/erros ICE. Revise a saida acima.'
}

$h = (Get-FileHash $Msi -Algorithm SHA256).Hash

Write-Host "`nPRONTO" -ForegroundColor Green

Write-Host "  EXE:    $AgentExe"

Write-Host "  MSI:    $Msi  ($([math]::Round((Get-Item $Msi).Length / 1MB, 1)) MB)"

Write-Host "  SHA256: $h"

Write-Host "`nProximo passo:"
Write-Host "  PowerShell como ADMINISTRADOR:"
Write-Host "  packaging\Test-Msi.ps1"
