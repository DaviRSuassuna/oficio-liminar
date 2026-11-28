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

## Parte E: cabeçalho do ofício, formatação e layout (Davi, 27/11)
Substitui a decisão X10 (cabeçalho manual): agora o programa preenche o cabeçalho a partir do que o usuário digita.

Estrutura do modelo real (parágrafos e trechos):
- `OFÍCIO Nº ` | `xx` | `/` | `202` | `6` | `-GAB/PGE `
- `SGD Nº 202` | `6` | `/09069/` | `xx` | tab
- `  Palmas, ` | ... | `10 de novembro de 2026` | `.` (alinhado à direita)

| # | Requisito |
|---|---|
| E1 | Campos "Nº do ofício", "Nº SGD" e "Data" na janela (seção "Dados do ofício", antes dos campos do processo). Data com padrão = hoje, formato dd/mm/aaaa, validada |
| E2 | `oficio.preencher` recebe também `numero_oficio`, `sgd`, `data`. Ofício: troca o `xx` pelo número e o ano (`202`+`6`) pelo ano da data. SGD: o usuário digita só o final (o que hoje é `xx`), e o ano do SGD também vira o ano da data; o trecho `/09069/` do modelo é mantido. Data: "10 de novembro de 2026" vira a data por extenso em português ("27 de novembro de 2026"), sem depender de locale. Mantém a formatação dos trechos. Campo vazio deixa o texto do modelo como está. Localizar os trechos pelo texto do parágrafo (começa com "OFÍCIO Nº", "SGD Nº", e parágrafo com "Palmas," e data por extenso), não por índice fixo |
| E3 | Dispositivo com vários parágrafos vira vários parágrafos no Word: o primeiro no lugar do marcador e os seguintes inseridos logo depois, copiando a formatação do parágrafo do marcador (alinhamento, recuos, espaçamento, fonte do trecho). Sem quebras de linha soltas. Linhas da decisão que são continuação do mesmo parágrafo (sem ponto final e próxima começando com minúscula) são juntadas |
| E4 | Sem pontuação duplicada: se o valor já termina em ".", o " ." que vem logo após o marcador no modelo é removido. Vale para qualquer campo |
| E5 | Layout em etapas: "1. Modelo" (só o arquivo modelo); "2. Processo no Chrome": lista de abas ocupando a largura e, abaixo, os botões "Atualizar abas" e "Ler processo" lado a lado (Ler processo como botão principal); "3. Conferir e gerar" |
| E6 | "Criar atalho do Chrome" sai da tela e vai para um menu no topo ("Ferramentas > Criar atalho do Chrome"), junto com "Ferramentas > Abrir pasta de saída" |
| E7 | A etapa 3 (dados do ofício + 9 campos) fica numa área com barra de rolagem vertical (Canvas + Scrollbar, rolagem com a roda do mouse quando o cursor estiver sobre ela). A barra inferior com "Nome do arquivo", "Gerar ofício" e "Abrir pasta" fica sempre visível, fixa embaixo, em qualquer tamanho de janela |
| E8 | Nome do arquivo: campo editável, preenchido após a leitura com "Oficio - <autos>" (sem extensão; o programa põe .docx e remove caracteres inválidos do Windows) |
| E9 | Pasta de saída: some da tela. Ao clicar "Gerar ofício", se não houver pasta salva, abre o seletor de pasta; a escolha fica salva no config. A barra inferior mostra "Salvando em: <pasta>" com um link/botão "Alterar". Se o arquivo existir, pergunta se sobrescreve |
| E10 | Testes: E2, E3, E4 com o modelo criado no teste (imitando a estrutura de trechos acima) e com `dados-reais/` quando existir (pula se não) |

## Parte F: ícone, leitura de PDF, ajustes (Davi, 27/11)
| # | Requisito |
|---|---|
| F1 | Ícone genérico do programa (documento com uma seta/raio, cores sóbrias) gerado por código Python só com biblioteca padrão ou já instalada, salvo em `repetitivo/recursos/icone.ico` (16, 32, 48, 256 px) e `icone.png`. Usado como ícone da janela (`iconbitmap`/`iconphoto`) |
| F2 | Menu Ferramentas ganha "Criar atalho do programa": atalho na Área de Trabalho "Ofício Liminar" que roda o app com o Python do .venv (pythonw, sem console) e usa o ícone. Mesmo mecanismo de `atalho.py` |
| F3 | Leitura de PDF: se a aba escolhida for PDF (URL termina em .pdf, ou Content-Type application/pdf, ou visualizador de PDF do Chrome), baixar os bytes com `pagina.context.request.get(url)` (usa a sessão/cookies do Chrome) e extrair texto com `pypdf` (nova dependência, fixar em requirements.txt). A lista de abas mostra PDFs com "[PDF]" e eles contam como lidos (não são "não processo") |
| F4 | Classificação do texto: com "DISPOSITIVO" ou "DESPACHO/DECISÃO" é decisão (preenche dispositivo, UC, e autos/autor/juízo do cabeçalho se vazios; evento vem do título "Evento N - ..." se houver); senão é página do processo (campos do processo). Ao ler, só preenche campos vazios ou "PREENCHER"; não apaga o que já está preenchido. Status diz quais campos vieram |
| F5 | O rótulo de ajuda da aba selecionada (ex.: "Aba selecionada é uma página de detalhes do processo") fica embaixo da lista de abas, não acima |
| F6 | Nº do ofício e final do SGD: config guarda o último usado ao gerar; ao abrir/limpar, sugere último+1 (mantendo zeros à esquerda). Data: hoje. Editáveis |
| F7 | Simulador: rota que serve a decisão 10 como PDF (gerada uma vez pelo teste ou no início com Chrome headless `page.pdf`, ou PDF estático gerado por script e versionado com dados inventados). Teste E2E lendo a aba PDF |
| F8 | Testes para F4, F6 e extração de PDF |

## Parte G: interface em pywebview e pacote instalável (Davi, 27/11)

- Duas telas com HTML, CSS e JS locais no pywebview. A primeira seleciona um modelo salvo e uma aba do Chrome ou um PDF pesquisável. A segunda mostra a prévia editável do Word, os dados do ofício e as pendências. A prévia segue os rótulos do modelo e a regra X11.
- O config migra o modelo salvo para uma lista. Adicionar exige nove marcadores válidos. Renomear e remover alteram a lista. A data de último uso é atualizada ao gerar o ofício.
- A leitura reaproveita a extração e a classificação de PDF das abas. A releitura preenche os campos pendentes e preserva as edições. A geração mantém o nome padrão, pede confirmação para substituir um arquivo e oferece abrir o ofício ou a pasta.
- O menu permite alterar a pasta e criar atalhos. O botão Abrir Chrome eproc usa o mesmo perfil do atalho e verifica a porta 9222 antes de abrir. A primeira execução do executável pergunta se deve criar os atalhos.
- `python -m repetitivo.app` e `--simulador` continuam disponíveis. `python scripts/empacotar.py` cria `dist/Oficio Liminar.zip` com a distribuição onedir, a interface, os recursos e o driver do Playwright.

## Ajustes de 28/11 (Davi)
- Pacote é um único `dist/Oficio Liminar.exe` (PyInstaller onefile), sem zip. Só Windows por enquanto.
- Sem atalho "Chrome eproc" na Área de Trabalho: o Chrome especial abre só pelo botão "Abrir Chrome eproc" do programa. A primeira execução oferece apenas os atalhos do programa (Área de Trabalho e Menu Iniciar). O Chrome abre na tela inicial, sem ir direto ao eproc.

## Parte H: marcadores com nome nos modelos (Davi, 28/11)

- Modelos Word aceitam `{{JUIZO}}`, `{{COMARCA}}`, `{{AUTOS}}`, `{{CHAVE}}`, `{{AUTOR}}`, `{{DOCUMENTO}}`, `{{TIPO_DOCUMENTO}}`, `{{DISPOSITIVO}}`, `{{EVENTO}}`, `{{UC}}`, `{{NUMERO_OFICIO}}`, `{{SGD}}`, `{{DATA}}` e `{{ANO}}`. Podem aparecer em qualquer ordem, ser omitidos ou repetidos. Marcadores partidos pelo Word herdam a formatação do primeiro trecho.
- O modo antigo com exatamente nove `PREENCHER` mantém o preenchimento e o cabeçalho originais. Misturar os modos ou usar nome desconhecido invalida o modelo. O erro de nome desconhecido mostra as opções aceitas.
- `TIPO_DOCUMENTO` segue X11. `DISPOSITIVO` conserva os parágrafos. `DATA` sai por extenso. `ANO` vem da data e `SGD` usa o formato ano/09069/final. Campos sem valor saem como `PREENCHER`, inclusive `SGD` sem data ou sem final.
- A prévia, as pendências e os lidos do processo usam os campos do modelo. A edição mostra o número do documento para calcular o tipo e a data para calcular o ano ou o SGD. Modelos antigos mantêm todos os campos.
- A engrenagem abre o guia em PDF e salva uma cópia do Word fictício. O executável inclui ambos em recursos e abre o guia a partir de uma cópia em `%LOCALAPPDATA%\Repetitivo`.
- `scripts/converter_modelo.py <entrada.docx> <saida.docx>` converte os modelos antigos com base na ordem dos nove campos e nas regras de cabeçalho da Parte E.

## Parte J — Complementar a conferência com outro PDF (Davi, 28/11)

- Use **Ler outro PDF**, ao lado de **Reler processo**, para selecionar um PDF na conferência iniciada pelo Chrome ou por PDF. A leitura preenche só campos vazios ou pendentes, preserva as edições e atualiza a prévia, as pendências e os lidos do processo. O aviso informa quais campos o PDF preencheu.
- **Reler processo** continua usando a origem inicial. Um PDF sem texto pesquisável exibe uma mensagem e preserva os dados da conferência.
- O manual mostra como complementar a página do processo com o PDF da decisão. Os avisos flutuantes ficam ocultos durante as capturas fictícias.
