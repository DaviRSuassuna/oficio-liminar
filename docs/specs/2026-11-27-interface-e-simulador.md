# Spec: interface melhor e simulador do eproc

Continua `docs/specs/2026-11-27-prototipo.md`. Mesma branch `feat/prototipo`.

## Por quê
- O Davi quer uma interface mais agradável de usar (pedido de 27/11).
- Só o JP tem acesso ao eproc. Precisamos testar o fluxo completo (Chrome, clique da chave, DECDESP, popup da decisão, geração do Word) sem acesso.

## Parte A: simulador
| # | Requisito |
|---|---|
| S1 | `simulador/` com HTML estático e dados **inventados** (nome, CPF, UC e processo falsos; sem nada de `dados-reais/`). Imita o que `eproc.py` procura: página `controlador.php?acao=processo_selecionar` com Nº do processo, Classe, Órgão Julgador (`#txtOrgaoJulgador`), tabela de partes com `th` AUTOR e RÉU (ESTADO DO TOCANTINS), um ícone `img[title="Chave do processo"]` que, ao ser clicado, mostra "Chave do processo: <chave>" (JS simples), e tabela de eventos com várias linhas, duas delas com link `DECDESPA1` (eventos 4 e 10), cada link abrindo em nova aba (`target="_blank"`) a decisão (`controlador.php?acao=acessar_documento&...`) |
| S2 | A decisão do evento 10 imita a estrutura do texto real (cabeçalho, I - RELATÓRIO, II - FUNDAMENTAÇÃO, III - DISPOSITIVO, "Cidade-TO, data certificada no sistema.", "Documento eletrônico assinado por ..."), com textos inventados. A do evento 4 é diferente, para provar que o programa pega o último |
| S3 | Servidor local em `repetitivo/simulador.py` com `http.server` (biblioteca padrão), em `127.0.0.1` porta livre, servindo os arquivos sob o caminho `/eprocV2_prod_1grau/`. Como os arquivos são estáticos, mapear `controlador.php?acao=...` para o arquivo HTML certo pelo parâmetro `acao` (e `evento` para a decisão) |
| S4 | `eproc.ler_processo(host=E_PROC_HOST)`: o host aceito vira parâmetro (padrão: o real). Nenhuma outra mudança de comportamento para o eproc real |
| S5 | `python -m repetitivo.app --simulador`: sobe o servidor, abre o Chrome instalado (procurar `chrome.exe` nos caminhos padrão do Windows; mensagem clara se não achar) com `--remote-debugging-port=9222 --user-data-dir=<pasta temporária>` já na página do processo simulado, e a janela passa a ler desse host. A barra de título ou o status mostra "MODO SIMULADOR" |
| S6 | Teste E2E pytest (`tests/test_simulador.py`): sobe o servidor, abre o Chrome em modo headless com CDP, roda `ler_processo(host=...)` e `extrair_campos`, confere os 9 campos (incluindo a chave revelada pelo clique e o evento 10) e gera o .docx com 0 "PREENCHER". Pula (`pytest.skip`) se o Chrome não estiver instalado. Encerra o Chrome e o servidor ao final |

## Parte B: interface (tkinter + ttk, sem dependência nova)
| # | Requisito |
|---|---|
| I1 | Layout em 3 etapas numeradas e claras: "1. Modelo e pasta", "2. Ler processo", "3. Conferir e gerar" |
| I2 | Cabeçalho com o nome "Ofício de Liminar - SEFAZ" e uma linha de ajuda curta. Tema ttk "clam" ou "vista" com fonte Segoe UI, espaçamentos consistentes, botão principal destacado |
| I3 | Barra de status embaixo: "Pronto", "Lendo processo...", "Leitura concluída: N campos encontrados, M para preencher", erros em vermelho. Botão "Ler processo" desabilitado durante a leitura |
| I4 | Campos vazios ou "PREENCHER" destacados (fundo amarelo claro) e o destaque some quando o usuário digita |
| I5 | Botão "Copiar" ao lado de cada campo (área de transferência via tkinter) |
| I6 | Lembrar modelo e pasta escolhidos entre execuções, em `%APPDATA%\Repetitivo\config.json` |
| I7 | Ao gerar: mensagem com o caminho e botão "Abrir pasta" (`os.startfile`) |
| I8 | Janela redimensionável; dispositivo ocupa o espaço extra; tamanho mínimo que caiba em 1366x768 |
| I9 | Lógica (eproc, extração, ofício) continua fora do `app.py`. Thread de leitura só fala com o tkinter pela fila |

## Fora do escopo
PyInstaller, classe da ação, outros modelos.

## Verificação
- `.venv\Scripts\python -m pytest -q -p no:cacheprovider --basetemp=%TEMP%\rep-pytest-N` verde, incluindo o E2E.
- `python -m repetitivo.app --simulador` abre o Chrome e a janela, e o fluxo completo gera o ofício.

## Parte C: escolher a aba do processo (pedido do Davi, 27/11)
| # | Requisito |
|---|---|
| A1 | `eproc.listar_abas(host)` devolve as abas de detalhes do processo do eproc abertas no Chrome (CDP), cada uma com um identificador estável na sessão, o número do processo (do parâmetro `num_processo` da URL formatado no padrão CNJ, ou do texto da página) e o título |
| A2 | `ler_processo(host, aba=None)` lê a aba escolhida; sem escolha, mantém o comportamento atual |
| A3 | Na etapa 2 da janela: lista suspensa "Processo aberto no Chrome" mostrando "<nº do processo> - <título curto>", botão "Atualizar abas", e a lista é atualizada ao abrir a janela e antes de cada leitura se estiver vazia. Sem abas: status explica o que abrir. A busca de abas também roda fora da thread do tkinter |
| A4 | Simulador: dois processos fictícios diferentes (outro autor, outra UC, outro número), cada um em sua aba ao iniciar `--simulador`. Rota pelo parâmetro `num_processo` |
| A5 | Teste E2E: com as duas abas, `listar_abas` devolve 2 e ler cada uma traz os dados do processo certo |
