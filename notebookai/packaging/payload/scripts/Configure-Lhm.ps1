param([ValidateSet('install', 'remove')][string]$Action = 'install')
$ErrorActionPreference = 'Stop'
$rule = 'NotebookAI-LHM-Block-Remote-8085'
$prefix = 'http://+:8085/'
if ($Action -eq 'remove') {
    Get-NetFirewallRule -Name $rule -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
    & netsh.exe http delete urlacl "url=$prefix" | Out-Null
    exit 0
}

# A versão 0.9.6 recua para o prefixo + mesmo quando recebe 127.0.0.1.
# Reserva a URL para usuários comuns e impede a entrada pela rede.
$existingRule = Get-NetFirewallRule -Name $rule -ErrorAction SilentlyContinue
if (-not $existingRule) {
    New-NetFirewallRule -Name $rule -DisplayName 'NotebookAI: bloquear acesso remoto ao LHM' `
        -Direction Inbound -Action Block -Protocol TCP -LocalPort 8085 -Profile Any | Out-Null
}
& netsh.exe http add urlacl "url=$prefix" 'sddl=D:(A;;GX;;;BU)' | Out-Null
if ($LASTEXITCODE -ne 0 -and -not $existingRule) {
    throw "Falha ao reservar $prefix para o LHM: $LASTEXITCODE"
}
