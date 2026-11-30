# Interface grafica do NotebookAI (pywebview + Tailwind)

Janela sem moldura (WebView2 no Windows 11) com front-end em HTML/Tailwind/JavaScript puro e a ponte Python em `gui/bridge.py`.
O Agent continua sendo o UNICO que grava no banco; a GUI le o SQLite em modo somente leitura (`mode=ro`) e coleta ao vivo
com os mesmos coletores enquanto a janela esta aberta (sem Event Log: os eventos vem do banco).

## Executar
    pip install -r requirements-gui.txt
    python NotebookAI.py                 # usa NotebookAI_runtime/ ao lado do programa (mesma pasta do Agent)
    python NotebookAI.py --root "C:\caminho\NotebookAI_runtime" --debug

## Desenvolver no navegador (sem pywebview)
    python tests/seed_demo_db.py /tmp/demo 8        # banco de DEMONSTRACAO (valores sinteticos)
    python -m gui.devserver --root /tmp/demo --demo # http://127.0.0.1:8765/ ; --demo completa campos e MARCA a tela
    python tests/gui_shots.py saida/ /tmp/demo      # fotografa as paginas (selenium + firefox + geckodriver)

## Recompilar o CSS (Tailwind standalone, sem Node)
    cd gui/web && tailwindcss -i input.css -o app.css --minify

## Mapa
| Arquivo | Funcao |
|---|---|
| `gui/main.py` | cria a janela pywebview e liga a ponte |
| `gui/bridge.py` | metodos publicos = API do JS (live, chart, history, apps_now, apps_rank, events, settings, about, export_csv ...) |
| `gui/engine.py` | motor ao vivo somente leitura |
| `gui/data.py` | leitura do SQLite, faixas de tempo ponderadas, classificacao dos eventos |
| `gui/sysinfo.py` | Windows/modelo/consumo do Agent |
| `gui/web/` | `index.html`, `app.js`, `input.css` -> `app.css` |

## Regras de dados
* Valor ausente aparece como N/D; nada e inventado nem interpolado. Trechos sem gravacao ficam em branco nos graficos.
* O grafico de uso e historico: media ponderada pelo tempo dos intervalos gravados (o Agent nao grava amostras).
* "severity" no banco significa "forca corte de intervalo", nao importancia: a GUI classifica pelo tipo do evento.
* Sem emojis: icones sao SVG proprios (`ICONS` em `app.js`).

## Gerar o executavel de teste (Windows)
De duplo clique em `build_gui_exe.bat` na raiz do projeto (Python 3.12 com o launcher `py`). Ele cria um ambiente virtual, instala as
dependencias, compila com `NotebookAIGui.spec` e roda `NotebookAI.exe --selftest`, mostrando o JSON de verificacao (tambem gravado em
`%APPDATA%\NotebookAI\selftest.json`). Resultado em `dist\NotebookAI\NotebookAI.exe`.

## Documentos desta pasta
* `STATUS_PLANO.md`: estado de cada fase do plano, com evidencia e o que ficou pendente.
* `CHECKLIST_WINDOWS.md`: roteiro de validacao no Windows real.

## Testes
    python tests/test_gui.py        # camada de dados e ponte (10 testes)
    python tests/perf_gui.py        # desempenho com 30 dias de dados
    python tests/soak_gui.py 150    # consumo de memoria/CPU em uso continuo
    python -m gui.main --selftest   # verifica pacote, ponte e banco (tambem no .exe)

## Pendencias conhecidas
* Validacao no Windows real (ver `CHECKLIST_WINDOWS.md`): leitura do banco sem elevacao, WebView2, icones reais dos aplicativos,
  escalas de tela, teste de 24 h.
* Parametros de gravacao continuam somente leitura (o Agent ainda nao le arquivo de configuracao).
* Aplicativos: sem consumo em segundo plano nem inicio/fim de processo (o Agent nao grava isso).
* O executavel da GUI deve ser gerado no Windows (`pyinstaller NotebookAIGui.spec`) e incluido no seu pacote WiX.
