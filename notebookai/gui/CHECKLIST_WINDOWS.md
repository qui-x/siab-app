# Roteiro de validacao no Windows real

Pre-requisitos: Agent instalado (MSI) e em execucao com a tarefa agendada, LibreHardwareMonitor em execucao como administrador com o
Remote Web Server ligado, e a GUI executada como USUARIO COMUM (sem elevacao).

1. **Leitura do banco sem elevacao (o item de maior risco).** Execute `NotebookAI.exe --selftest`.
   Esperado: codigo de saida 0 e `db_health.state = "ok"`. Se vier `permission`, a pasta de dados nao esta legivel para o usuario;
   se vier `locked` de forma persistente, anote. Em ambos os casos mande o JSON impresso.
2. **Abrir a interface.** Painel deve mostrar "Monitorando", valores de CPU/GPU/RAM/SSD/bateria. Compare CPU e RAM com o Gerenciador de Tarefas.
3. **Campos que antes eram N/D.** Clock da GPU, temperatura do SSD e capacidade total da bateria (40,3 Wh no seu notebook) devem aparecer.
   Clique em cada cartao: a gaveta lista os sensores; confirme os nucleos P1, P2, E1 a E8.
4. **Aplicativos.** A aba "Agora" lista os processos; confirme se os icones reais aparecem. Se a janela fechar ao abrir essa aba, defina
   `NOTEBOOKAI_NO_ICONS=1` (ou `"app_icons": false` em `%APPDATA%\NotebookAI\gui.json`) e me informe.
5. **Historico/Eventos** depois de 1 hora de uso com o Agent gravando: graficos, detalhe de intervalo, comparacao de metricas, exportacao CSV
   (abrir no Excel: acentos corretos; arquivo em Documentos\NotebookAI).
6. **Diagnostico** em Configuracoes: todos os itens devem fazer sentido; confira o aviso de exposicao da porta 8085 (o ideal e "somente local").
7. **Minimizar a janela** e observar no Gerenciador de Tarefas o consumo da GUI (deve cair a quase zero); restaurar e ver os dados voltarem.
8. **Escalas de tela** 100%, 125% e 150%: nenhum texto cortado nem barra horizontal; janela no tamanho minimo (1120x740).
9. **Instancia unica:** abrir a GUI duas vezes mostra a mensagem "ja esta aberto".
10. **WebView2 ausente** (maquina virtual limpa): deve aparecer a mensagem com o endereco de instalacao.
11. **Teste de 24 h** com a janela aberta: o rodape mostra o consumo da interface; anote o valor no inicio e no fim.

12. **Maquina limpa (ou VM) com o MSI recem-instalado.** Confirme se a temperatura da CPU aparece sem nenhuma instalacao manual de driver.
    O `packaging/` atual nao cita o PawnIO e, segundo a documentacao do LHM 0.9.x, a leitura da CPU depende dele; neste teste o item
    "Driver PawnIO" do diagnostico mostra a evidencia. O seu notebook ja entrega a temperatura, entao nao serve como prova.

Onde olhar quando algo falha: `%APPDATA%\NotebookAI\gui.log` (erros da GUI), `Logs\` da pasta de dados (TXT do Agent) e a aba Configuracoes.
