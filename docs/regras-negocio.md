# Regras de negócio (RASCUNHO, aguardando aprovação)

Fonte única até agora: script enviado pelo JP no WhatsApp em 25/11/2026,
guardado em `referencia/extracao_eproc_jp_original.py` (abaixo, `ref:<linha>`).
Os áudios da conversa não vieram na exportação.

## Objetivo
| # | Regra | Fonte |
|---|---|---|
| O1 | Automatizar um expediente repetitivo: ler um processo aberto no eproc e montar um texto padrão a partir dele | ref:5-14 |
| O2 | O processo é lido do Chrome que o usuário já abriu e logou (CDP, porta 9222), sem login automático | ref:6, ref:24 |
| O3 | O texto final vai para a área de transferência do Windows | ref:13, ref:331-355 |
| O4 | O JP pediu um programa que "mexa com word e pg da web" | chat 19/11 08:36 |

## Dados extraídos do processo
| # | Campo | Origem | Fonte |
|---|---|---|---|
| D1 | Juízo e Comarca | "Órgão Julgador", dividido em "Juízo X" e "Comarca de <cidade>" | ref:62-76 |
| D2 | Autos | número CNJ `NNNNNNN-DD.AAAA.J.TR.OOOO` | ref:188-190 |
| D3 | Classe da ação | campo Classe do processo | ref:135-151 |
| D4 | Chave do processo | aparece após clicar no ícone de chave do cabeçalho | ref:7, ref:176-185, ref:253-277 |
| D5 | Autor e CPF/CNPJ | formato "NOME (doc) - Pessoa Física/Jurídica" | ref:154-173 |
| D6 | O autor nunca é o "Estado do Tocantins" | ref:170 |
| D7 | Evento | nº do evento do **último** DECDESP da lista | ref:9, ref:280-290, ref:415 |
| D8 | Dispositivo | texto da decisão desde "DISPOSITIVO" (ou "ante o exposto / diante do exposto / isto posto") até a assinatura, sem cabeçalhos e rodapés do PDF | ref:193-237 |
| D9 | UC | número da unidade consumidora, ex.: 000.000.000-00 | ref:240-250 |
| D10 | Campo não encontrado vira "PREENCHER" no texto, para revisão manual | ref:313-324 |

## Modelo do expediente
| # | Regra | Fonte |
|---|---|---|
| M1 | Texto fixo dirigido a "Vossa Excelência", ação contra o Estado do Tocantins, pedindo cumprimento da decisão | ref:27-33 |
| M2 | Tema: tutela de urgência que suspende ICMS sobre energia injetada e compensada (microgeração), inclusive encargos de rede | ref:33 |

## Decisões do Davi (26/11/2026)
| # | Decisão | Fonte |
|---|---|---|
| X1 | O Davi constrói o programa e depois ensina o JP como funciona | Davi, chat 26/11 |
| X2 | Programa desktop, roda só na máquina do JP, por segurança | Davi, chat 26/11 |
| X3 | Usa o Chrome do JP (sessão dele), lê os campos certos do eproc e preenche ou cola nos campos de destino | Davi, chat 26/11 |
| X5 | Interface: janela simples em Python (tkinter), com botão "Ler processo", campos para conferir e corrigir, e botões de copiar ou colar. Empacotada em .exe com PyInstaller, sem servidor | Davi aceitou a proposta, chat 26/11 |
| X6 | Primeira versão parte da lógica do script do JP, corrigida, e cobre só o expediente de ICMS microgeração | Davi, chat 26/11 |
| X7 | Testes usam página do eproc salva com dados trocados, a ser conseguida pelo Davi | Davi, chat 26/11 |
| X4 | Problema: copiar e colar repetido muitas vezes por dia. Escopo cresce aos poucos ("a gente vai vendo") | Davi, chat 26/11 |

## Dúvidas
0. Onde ficam os campos de destino: Word, outro sistema web, ou outra tela do eproc? (em aberto, Davi não sabe ainda)
1. Quem é o usuário e para quem vai o expediente? O texto sugere órgão do Estado do Tocantins oficiando alguém para cumprir a decisão, mas não confirma.
2. Onde entra o Word? Gerar .docx a partir de um modelo, colar num modelo existente, ou basta a área de transferência?
3. Só existe esse tipo de expediente (ICMS microgeração) ou haverá outros modelos?
4. É um processo por vez, ou uma lista de processos em lote?
5. Qual eproc: TJTO 1º grau? Precisaremos de uma página real (salva, sem dados pessoais) para testar os seletores.
6. Sempre o último DECDESP? E se a decisão relevante for outra?
7. Mais de uma UC por processo? O modelo diz "unidade(s)", o código pega só a primeira.
