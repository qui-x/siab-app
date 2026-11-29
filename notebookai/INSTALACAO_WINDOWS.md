# NotebookAI para Windows

Execute em Windows 10/11 x64 com Python 3.11–3.13, .NET SDK 8 e acesso ao pacote do LibreHardwareMonitor:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\Build-Msi.ps1 -Version 0.3.1
```

O resultado fica em `packaging\output\NotebookAI-0.3.1-x64.msi`. O MSI instala a interface em `GUI\NotebookAI.exe`, o agente e o LibreHardwareMonitor, com atalho **NotebookAI**. Inicia a coleta na instalação e em cada entrada do usuário no Windows, sem executar o atalho de ativação separadamente. Ao fechar a interface, agente e LHM continuam em segundo plano; o atalho **NotebookAI** reabre o painel.

O LHM instalado serve dados ao agente na porta 8085. O instalador reserva a URL necessária e bloqueia conexões de entrada pela rede no Firewall do Windows; a desinstalação remove a regra e a reserva. Alguns sensores exigem privilégios administrativos ou drivers; se o Windows impedir o acesso, esses sensores podem ficar indisponíveis mesmo com o programa empacotado. O WebView2 Runtime é requisito para a interface. Após gerar o MSI, execute `packaging\Test-Msi.ps1` e verifique em um Windows real instalação, fechamento da janela, reinício e desinstalação.

O instalador contém o LHM quando o build é feito sem `-SkipLhm`. Caso o download falhe, forneça o ZIP oficial com `-LhmZip <arquivo>`; a compilação confere seu SHA-256 com `packaging\lhm.sha256`.

O GitHub Actions testa a instalação, a configuração de início automático e do firewall, a GUI, o agente e a desinstalação. O runner Windows pode iniciar o processo gráfico do LHM sem oferecer uma sessão interativa; por isso a leitura efetiva dos sensores permanece como verificação obrigatória no computador de destino. Execute `packaging\Test-Msi.ps1 -MsiPath <arquivo.msi> -RequireLhmHttp` numa sessão interativa para exigir uma resposta do servidor HTTP local.
