# NotebookAI para Windows

Execute em Windows 10/11 x64 com Python 3.11–3.13, .NET SDK 8 e acesso ao pacote do LibreHardwareMonitor:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\Build-Msi.ps1 -Version 0.3.3
```

O resultado fica em `packaging\output\NotebookAI-0.3.3-x64.msi`. O MSI instala a interface em `GUI\NotebookAI.exe`, o agente e o LibreHardwareMonitor, com atalho **NotebookAI**. Inicia a coleta na instalação e em cada entrada do usuário no Windows, sem executar o atalho de ativação separadamente. Ao fechar a interface, agente e LHM continuam em segundo plano; o atalho **NotebookAI** reabre o painel.

O LHM instalado serve dados ao agente na porta 8085. O instalador reserva a URL necessária e bloqueia conexões de entrada pela rede no Firewall do Windows; a desinstalação remove a regra e a reserva. Alguns sensores exigem privilégios administrativos ou drivers; se o Windows impedir o acesso, esses sensores podem ficar indisponíveis mesmo com o programa empacotado. O WebView2 Runtime é requisito para a interface. Após gerar o MSI, execute `packaging\Test-Msi.ps1` e verifique em um Windows real instalação, fechamento da janela, reinício e desinstalação.

O instalador contém o LHM quando o build é feito sem `-SkipLhm`. Caso o download falhe, forneça o ZIP oficial com `-LhmZip <arquivo>`; a compilação confere seu SHA-256 com `packaging\lhm.sha256`.

O GitHub Actions testa a instalação, a configuração de início automático e do firewall, a GUI, o agente e a desinstalação. O runner Windows pode iniciar o processo gráfico do LHM sem oferecer uma sessão interativa; por isso a leitura efetiva dos sensores permanece como verificação obrigatória no computador de destino. Execute `packaging\Test-Msi.ps1 -MsiPath <arquivo.msi> -RequireLhmHttp` numa sessão interativa para exigir uma resposta do servidor HTTP local.


## Persistência e recuperação (desde 0.3.2)
- Pasta padrão: `%APPDATA%\NotebookAI\NotebookAI_runtime`. Todos os inicializadores usam a mesma pasta; `NOTEBOOKAI_ROOT` ou `--root` permitem um destino alternativo explicitamente.
- `Pending/` mantém registros pendentes em arquivos JSON até o commit do SQLite. A tabela `txt_outbox` permite retomar a exportação TXT sem duplicar registros completos.
- `agent-status.json` informa a atividade e a fila; `agent-errors.log` registra falhas. O supervisor reinicia o processo se ficar sem heartbeat.
- Um banco comprovadamente corrompido é preservado em `Data/recovery/` antes da criação de um novo. Dados já existentes em pastas antigas são preservados; a união de bancos antigos não é feita automaticamente. Não apague os arquivos de recuperação.
- O registro do intervalo em andamento permanece em memória até seu fechamento. Falha simultânea de todos os destinos graváveis pode impedir a persistência; não há garantia de recuperação de amostras que nunca chegaram ao disco.
- Na primeira abertura de um banco anterior válido, os dias que têm dados no SQLite mas não possuem TXT são reconstruídos. Arquivos TXT existentes são mantidos, mesmo se incompletos.

## Recuperar histórico de instalações anteriores (0.3.3)

Em **Configurações → Recuperar histórico**, verifique as pastas antigas, confira as quantidades de registros e o período, marque a confirmação e clique em **Importar histórico**. O Agent precisa estar em execução. A importação é registrada em uma fila durável, e não exige fechar o painel.

- A ferramenta procura a pasta antiga em Program Files, não altera os originais e cria cópias do banco atual, do banco anterior e dos TXT em `LegacyImports/`.
- Registros compatíveis são integrados no SQLite e exportados para o histórico TXT; duplicatas exatas são puladas. Intervalos sobrepostos com conteúdo diferente são preservados na cópia do banco antigo, não somados nos gráficos.
- TXT antigos com conteúdo diferente do arquivo atual são preservados em arquivos separados. Se o SQLite antigo estiver ilegível ou incompatível, os TXT podem ser recuperados, mas não são interpretados como registros para os gráficos.
- A interface mostra o resultado e permite abrir a cópia de segurança. Se houver exportações pendentes, o Agent tentará novamente; não apague a pasta de dados.
