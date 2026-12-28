$ErrorActionPreference = 'Stop'
$test = Join-Path ([IO.Path]::GetTempPath()) ("nai-watchdog-" + [Guid]::NewGuid().ToString('N'))
$scriptDir = Join-Path $test 'scripts'
$runtime = Join-Path $test 'runtime'
$stub = Join-Path $test 'NotebookAIAgent.exe'
$supervisor = $null
$oldRoot = $env:NOTEBOOKAI_ROOT
$oldAge = $env:NOTEBOOKAI_WATCHDOG_SECONDS
try {
    New-Item -ItemType Directory -Path $scriptDir,$runtime -Force | Out-Null
    Copy-Item (Join-Path $PSScriptRoot '../packaging/payload/scripts/Start-Background.vbs') $scriptDir
    $src = Join-Path $test 'Agent.cs'
    'public class Agent { public static void Main(string[] args) { System.Threading.Thread.Sleep(System.Threading.Timeout.Infinite); } }' | Set-Content -Path $src -Encoding UTF8
    $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    & $csc /nologo /target:exe "/out:$stub" $src
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $stub)) { throw 'Failed to build watchdog stub' }
    $env:NOTEBOOKAI_ROOT = $runtime
    $env:NOTEBOOKAI_WATCHDOG_SECONDS = '10'
    $vbs = Join-Path $scriptDir 'Start-Background.vbs'
    $supervisor = Start-Process -FilePath 'wscript.exe' -ArgumentList @('//B','//Nologo',('"' + $vbs + '"')) -PassThru
    $first = $null
    $second = $null
    $deadline = (Get-Date).AddSeconds(65)
    do {
        $proc = Get-Process NotebookAIAgent -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $stub } | Select-Object -First 1
        if ($proc) {
            if (-not $first) { $first = $proc.Id; Write-Host "Stalled agent PID: $first" }
            elseif ($proc.Id -ne $first) { $second = $proc.Id; break }
        }
        if ($supervisor.HasExited) { throw 'Supervisor exited unexpectedly' }
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $deadline)
    if (-not $first -or -not $second) { throw 'Supervisor did not restart a present but stalled process without heartbeat' }
    Write-Host "WATCHDOG_PASS: stalled PID $first restarted as PID $second"
} finally {
    if ($supervisor -and -not $supervisor.HasExited) { Stop-Process -Id $supervisor.Id -Force -ErrorAction SilentlyContinue }
    Get-Process NotebookAIAgent -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $stub } | Stop-Process -Force -ErrorAction SilentlyContinue
    $env:NOTEBOOKAI_ROOT = $oldRoot
    $env:NOTEBOOKAI_WATCHDOG_SECONDS = $oldAge
    Start-Sleep -Milliseconds 300
    Remove-Item -LiteralPath $test -Recurse -Force -ErrorAction SilentlyContinue
}
