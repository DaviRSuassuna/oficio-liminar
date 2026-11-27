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

## Parte D: Chrome do usuário, todas as abas e simulador fiel (Davi, 27/11)
Decisões do Davi: o programa nunca abre o Chrome; o JP usa um atalho "Chrome eproc" com depuração ligada (perfil próprio, exigência do Chrome para CDP). A lista mostra todas as abas, processos primeiro.

| # | Requisito |
|---|---|
| D1 | O app nunca lança o Chrome (nem em `--simulador`). Ao abrir, já lista as abas. Sem conexão na 9222, o status diz: "Abra o Chrome pelo atalho Chrome eproc" e o botão "Atualizar abas" tenta de novo |
| D2 | Lista com todas as abas do Chrome (tipo page). Abas de processo do host atual vêm primeiro, como "<nº processo> - <título>"; as demais como "<título> (<domínio>)". Ler uma aba que não é processo dá erro claro no status |
| D3 | `python -m repetitivo.atalho` e um botão "Criar atalho do Chrome" na etapa 1: cria na Área de Trabalho o atalho "Chrome eproc" para o chrome.exe com `--remote-debugging-port=9222 --user-data-dir="%LOCALAPPDATA%\Repetitivo\chrome-eproc"` (via PowerShell + WScript.Shell, só biblioteca padrão do Python). Mensagem clara se o Chrome não for encontrado |
| D4 | `python -m repetitivo.simulador` sobe só o servidor, em `127.0.0.1:8765` fixo (erro claro se ocupada), imprime as URLs dos dois processos e fica rodando até Ctrl+C. `app --simulador` só troca o host aceito para 127.0.0.1 |
| D5 | Refazer `simulador/processo.html` imitando o eproc real (ver `dados-reais/pag0.png` e `pag1.png`, só para o visual; dados continuam inventados): barra de acessibilidade no topo (Ir para conteúdo, Ir para menu, Pesquisa processual, A+, A-, contraste, Libras, Acessibilidade); título "Consulta Processual - Detalhes do Processo" com ícone de ajuda; botões pesquisar, imprimir, Voltar; quadro com borda contendo, em colunas, Nº do processo, Classe da ação, Competência, Data de autuação, Situação e, na linha de baixo, Órgão Julgador e Juiz(a) (rótulo pequeno, valor em negrito); ícone de chave ao lado do Nº do processo que revela "Chave do processo: <chave>"; blocos recolhíveis com "+" (Cálculo Judicial, Lembretes, Assuntos, Informações Adicionais); "Partes e Representantes" com tabela AUTOR / RÉU (autor com advogado e OAB, réu ESTADO DO TOCANTINS com procurador); "Ações" com botões Árvore, Audiência, Depósito Judicial; Filtros e "Pesquisar nos eventos"; tabela Eventos (Evento, Data/Hora, Descrição, Usuário, Documentos) com uns 15 eventos plausíveis em ordem decrescente (citação, intimações com prazo, publicado no DJEN, juntadas de guia, conclusão, "Decisão - Concessão - Liminar" com DECDESPA1, distribuído por sorteio), "Evento não gerou documento" e links de documentos (CERT1, PET1, MAND1, INIC1...). Fundo cinza claro, quadros brancos com borda cinza, fonte sem serifa tipo Roboto/Arial 13-14px, CSS embutido. Manter os seletores que eproc.py usa |
| D6 | Refazer as decisões (`decisao-*.html`) como documento: fundo branco, fonte serifada, cabeçalho centralizado (brasão genérico em SVG simples, Poder Judiciário, JUSTIÇA ESTADUAL, Tribunal de Justiça do Estado do Tocantins, vara fictícia, endereço fictício), linha "PROCEDIMENTO COMUM CÍVEL Nº ...", AUTOR/RÉU, título DESPACHO/DECISÃO, seções com parágrafos com recuo e justificados (ver `dados-reais/dec0.png`) |
| D7 | Testes atualizados: o E2E pode lançar seu próprio Chrome headless (só no teste). Testar D2 (abas não-processo listadas depois e leitura delas falha com mensagem) |
