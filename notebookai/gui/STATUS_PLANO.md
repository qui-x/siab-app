# Estado do plano da GUI (v2)

Legenda: FEITO e testado | FEITO, nao validado no Windows real | PENDENTE | PORTA (depende de aprovacao para mexer no Agent)

## Fase 0 - Fundamentos
| Item | Estado | Evidencia |
|---|---|---|
| GUI le o SQLite sem elevacao com o Agent elevado gravando | PENDENTE (maior risco) | roteiro em `CHECKLIST_WINDOWS.md`; `NotebookAI.exe --selftest` mostra o estado do banco |
| Politica de pastas (nada em Program Files) | FEITO e testado | exportacoes em Documentos\NotebookAI, preferencias e log em %APPDATA%; `test_export_range_and_prefs` |
| Contrato de dados e verificacao do esquema | FEITO e testado | `History.health()`: ausente / ok / bloqueado / sem permissao / incompativel / corrompido (`test_health_states`) |
| Mapeador `lhm.py` (nomes canonicos de GPU Intel, SSD, nucleos P/E, capacidade da bateria) | FEITO e testado | A INTEGRACAO COM O LHM JA EXISTIA E NAO FOI ALTERADA (poller, parser, coletor, empacotamento com LHM v0.9.6 e config pre-ajustada). O Agent ja gravava todas as leituras, inclusive as sem chave canonica (como `lhm.*`); e os perfis de sensor nao usam as quatro familias corrigidas. Mudou so a tabela de nomes, para a GUI achar esses sensores: `tests/test_lhm_real.py` com o seu `data_sample.json` (35 para 44 de 162 leituras com chave canonica, sem colisao); testes herdados passam |
| Banco de 30 dias e desempenho | FEITO e testado | `tests/perf_gui.py`: historico de 30 dias 15 ms, ranking 17 ms, exportacao 44 ms |

## Fase 1 - Historico
Detalhe de intervalo com todos os sensores, anterior/proximo e eventos do intervalo; tooltip no grafico; periodo predefinido ou personalizado;
comparacao de duas metricas (eixo duplo quando as unidades diferem); legenda clicavel; tendencia da bateria; tabela paginada;
exportacao CSV do periodo exato. FEITO e testado (testes + capturas).

## Fase 2 - Aplicativos
Painel por aplicativo (tempo por dia, por hora do dia, medias/picos, maiores intervalos), colunas ordenaveis, agrupamento por estado,
ranking por periodo. FEITO e testado. Icone real do exe: codificador PNG/conversao de cores testados; a chamada a API do Windows
(SHGetFileInfo/GDI) FEITO, NAO validado (o Wine travou neste ambiente). Protecoes: preferencia "Icones reais dos aplicativos" e
`NOTEBOOKAI_NO_ICONS=1`.
Limite mostrado na tela: o Agent so grava o aplicativo em primeiro plano.

## Fase 3 - Eventos
Agrupamento de repetidos, grafico por dia, detalhe com contexto (aplicativo em foco, estado do intervalo, vizinhos), glossario
conservador, atalho "Ver no Historico", atualizacao automatica (15 s) e indicador de eventos novos. FEITO e testado.
Importancia derivada do TIPO do evento (no Agent, severity=critico significa "forca o corte do intervalo").

## Fase 4 - Configuracoes e diagnostico
Checklist de 11 itens com evidencia e orientacao, alerta de exposicao da porta do LHM, visualizador de logs com busca e cauda de arquivos
grandes, relatorio do `--diagnostic` (em pasta temporaria, sem tocar no banco real), preferencias. FEITO e testado.
Limites: sem heartbeat no Agent, "gravando" e inferido pela presenca do processo e pela data do arquivo (heuristica rotulada).
Itens que so existem no Windows (PawnIO, tarefas, processo do LHM) aparecem como "nao verificavel" fora dele.

## Fase 5 - Mudancas no Agent (NAO feitas, aguardam decisao)
| Item | Destrava na GUI |
|---|---|
| Ler arquivo de configuracao na partida | edicao dos parametros de gravacao (hoje somente leitura) |
| Feed local ao vivo | a GUI para de coletar em paralelo (menos CPU) |
| Heartbeat | dizer com certeza se a gravacao esta viva |
| Gravar `app_sessions` | inicio/fim de aplicativo e uso em segundo plano |

## Fase 6 - Empacotamento
`NotebookAIGui.spec` (onedir, sem console, UPX desligado), verificacao do WebView2 com mensagem clara, instancia unica,
`--selftest`. FEITO; o binario congelado (build de analise no Linux) empacota os arquivos web e passa no selftest.
NAO alterado: seu fluxo WiX (`packaging/`). Para incluir a GUI: gerar `dist\NotebookAI`, acrescentar o componente e um atalho no Menu
Iniciar, e (opcional) o instalador bootstrapper do WebView2 para Windows 10. O executavel do Windows precisa ser gerado na sua maquina.

## Fase 7 - Qualidade
Pausa da coleta com a janela oculta (via `visibilitychange`), consumo da interface no rodape, teste de longa duracao de 150 s
(`tests/soak_gui.py`: cerca de 32 MB de RSS do processo Python, +2,1 MB, 1,9% de CPU; nao inclui os processos do WebView2),
layout verificado em 1536x1100 e 1120x740 (px CSS), log de erros da GUI (`%APPDATA%\NotebookAI\gui.log`), estados de carregamento e erro.
PENDENTE no Windows real: teste de 24 h, escalas de 125% e 150%, consumo total com o WebView2, pausa ao minimizar.
