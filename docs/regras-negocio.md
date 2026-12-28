# Regras de negócio (RASCUNHO, aguardando aprovação)

## Fontes
| Sigla | Fonte |
|---|---|
| ref:N | Script do JP (WhatsApp 25/11/2026), `referencia/extracao_eproc_jp_original.py`, linha N |
| modelo | Modelo Word `LIMN - SEF - SUSP SCEE.docx`, enviado pelo JP em 27/11/2026 |
| pagina | Página "Consulta Processual - Detalhes do Processo" do eproc TJTO 1º grau, salva em PDF (27/11) |
| decisao | Decisão do evento DECDESPA1, salva em PDF (27/11) |
| chat | Conversa de WhatsApp com o JP |

Os três arquivos reais ficam em `dados-reais/` (fora do git, têm dados pessoais).
Os áudios da conversa não vieram na exportação.

## Contexto
| # | Regra | Fonte |
|---|---|---|
| C1 | O ofício sai da PGE-TO (Subprocuradoria Fiscal e Tributária) para o Secretário da Fazenda, pedindo cumprimento de liminar | modelo |
| C2 | O fluxo é do eproc para o Word | chat 27/11 09:50 |
| C3 | O sistema de origem é o eproc TJTO 1º grau (`eproc1.tjto.jus.br/eprocV2_prod_1grau`) | pagina, rodapé |

## Dados extraídos
| # | Campo no ofício | De onde sai | Fonte |
|---|---|---|---|
| D1 | Juízo | Valor do "Órgão Julgador" da página, inteiro e com a cidade ("Juízo da 1ª Vara ... de <Cidade>"), sem o rótulo. No eproc o valor fica em `#txtOrgaoJulgador`; o rótulo fica em `#lblOrgaoJulgador` e não pode ser lido no lugar do valor | pagina, ref:62-76, Davi 28/11 |
| D1b | Classe da ação | "Classe da ação" da página (`#txtClasse`) ou, na decisão, a linha "<CLASSE> Nº <autos>". Sai como título ("Procedimento Comum Cível") | pagina, decisao, Davi 28/11 |
| D2 | Autos | "Nº do processo" da página, formato CNJ `NNNNNNN-DD.AAAA.J.TR.OOOO` | pagina, ref:188-190 |
| D3 | Chave do processo | Não aparece na página impressa. Precisa clicar no ícone de chave do cabeçalho | pagina, ref:7, ref:253-277 |
| D4 | Autor e CPF | Coluna AUTOR de "Partes e Representantes", formato `NOME ( doc ) - Pessoa Física` | pagina, ref:154-173 |
| D5 | O réu (Estado do Tocantins) nunca entra como autor | pagina, ref:170 |
| D6 | Evento | Número do evento cuja documentação é a decisão DECDESPA1 (descrição "Decisão - Concessão - Liminar") | pagina, decisao (título "Evento 10 - DECDESPA1") |
| D7 | Dispositivo | Texto da decisão a partir de "III - DISPOSITIVO" | decisao, chat 27/11 09:52 |
| D8 | Unidade consumidora | Na decisão, "unidade consumidora nº NNN.NNN.NNN-NN" | decisao, chat 27/11 09:52 |
| D9 | Campo não encontrado fica "PREENCHER", para o JP completar | modelo, ref:313-324 |
| D10 | A decisão aberta em HTML no Chrome (`acessar_documento`, aba "Evento N - DECDESPA1") é lida como fonte própria: juízo, classe, autos, autor, dispositivo, UC e evento | Davi 28/11 (foto da tela) |
| D11 | Após salvar no SGD, o aviso nativo de inclusão informa o nº do ofício (dígitos antes da primeira barra de IDENTIFICAÇÃO AUTOMÁTICA) e o final do nº SGD (dígitos após a última barra do número do documento). No cadastro, IDENTIFICAÇÃO fornece apenas uma sugestão para o nº do ofício e REFERÊNCIA vem vazia. | Davi, 28/11 (foto do aviso) |
| D11b | Qualquer tela do SGD marcada na leitura serve: o programa procura no texto o nº do documento (AAAA/OOOOO/NNNNNN, usa o final) e a identificação (NNNNN/AAAA/UNIDADE, usa o primeiro número). Se a tela mostrar mais de um número, nada é preenchido e o programa avisa | Davi, 28/11 |
| D16 | Se a decisão do evento já estiver aberta numa aba, o programa lê essa aba e não a fecha | Davi, 28/11 |
| D12 | Na conferência, o programa avisa quando o ano do SGD ou da identificação difere do ano da data do ofício, quando o órgão difere de 09069 ou quando a unidade da identificação difere de GAB. As divergências não bloqueiam a geração. | Davi, 28/11 (foto do aviso) |

## Modelo do ofício
| # | Regra | Fonte |
|---|---|---|
| M1 | O modelo Word tem 9 marcadores "PREENCHER", cada um inteiro num trecho de texto: juízo, classe da ação, autos, chave, autor, CPF, dispositivo, evento, UC | modelo |
| M2 | O programa preenche o próprio .docx, mantendo cabeçalho, rodapé, brasão e formatação | modelo |
| M3 | O modelo diz "CPF" (não "CPF/CNPJ"). A classe da ação ocupa o segundo marcador (ver X13) | modelo, ref:27, Davi 28/11 |
| M4 | Cabeçalho tem campos manuais: "OFÍCIO Nº xx/2026", "SGD Nº 2026/09069/xx" e a data | modelo |

## Decisões do Davi
| # | Decisão | Fonte |
|---|---|---|
| X1 | O Davi constrói o programa e depois ensina o JP como funciona | Davi, 26/11 |
| X2 | Programa desktop, roda só na máquina do JP, por segurança | Davi, 26/11 |
| X3 | Usa o Chrome do JP (sessão dele), sem login automático | Davi, 26/11 |
| X4 | Problema: copiar e colar repetido muitas vezes por dia. Escopo cresce aos poucos | Davi, 26/11 |
| X5 | Interface: janela tkinter com "Ler processo", campos para conferir e corrigir e "Gerar ofício". Empacotada em .exe com PyInstaller | Davi, 26/11 |
| X6 | Primeira versão parte da lógica do script do JP, corrigida, e cobre só este ofício | Davi, 26/11 |
| X8 | Objetivo atual: protótipo | Davi, 27/11 |
| X9 | Saída: botão para o usuário escolher a pasta onde salvar o .docx | Davi, 27/11 |
| X10 | Nº do ofício, final do SGD e data são digitados na janela e o programa preenche o cabeçalho (ano vem da data; data por extenso). Substitui a decisão anterior de deixar manual | Davi, 27/11 |
| X11 | Autor pessoa jurídica: o texto troca "CPF" por "CNPJ" | Davi, 27/11 |
| X12 | Protótipo transcreve o dispositivo inteiro (até antes de "<Cidade>-TO, data certificada"), editável na janela. Ajustar quando o JP responder | Davi, 27/11 (padrão provisório) |
| X13 | O segundo marcador do modelo, antes lido como comarca, recebe a classe da ação. A comarca deixa de ser campo; a cidade fica dentro do juízo. Substitui a decisão de 27/11 | Davi, 28/11 |
| X14 | Chave do processo: o protótipo tenta o clique no ícone, como o script do JP. Se falhar, o campo fica "PREENCHER" e editável | Davi, 27/11 (padrão provisório) |
| X7 | Testes usam os arquivos de `dados-reais/`, nunca versionados | Davi, 26/11 e 27/11 |
| X15 | Na tela inicial o usuário marca várias abas do Chrome ao mesmo tempo (processo, decisão, PDF, SGD). O programa lê cada uma e junta os campos. Para os números do cabeçalho, vale primeiro o aviso do SGD, depois a sugestão da tela de cadastro para o nº do ofício e, por fim, a sugestão automática. Abas com autos diferentes são recusadas. | Davi, 28/11 |
| X16 | O usuário escolhe vários documentos de uma vez, em PDF ou Word (.docx). As decisões têm prioridade sobre petições e outros documentos. Um documento que cita outro processo é aceito se também citar os autos lidos; senão, é recusado pelo nome. | Davi 22/12/2026 (vários documentos e Word); prioridade é padrão provisório |
| X17 | Na tela, os modelos se chamam "Modelo 1", "Modelo 2" etc., e a lista mostra o que cada um busca. O nome pode ser trocado no lápis | Davi, 22/12/2026 |

## Dúvidas
Perguntar ao JP: 1 e 7 (provisórios em X12 e X14).

1. **Dispositivo:** transcrever o dispositivo inteiro (até "Intimem-se. Cumpra-se.", com custas e citação) ou só a parte da tutela (DEFIRO, abrangência da UC, DETERMINO a suspensão e o prazo à SEFAZ)?
5. **Várias decisões:** se o processo tiver mais de um DECDESP, usar o último ou o da liminar?
6. **Várias UCs:** o modelo diz "unidade(s)". Juntar todas, separadas por vírgula?
7. **Chave do processo:** onde exatamente fica o ícone? Um print da tela depois do clique resolve.
9. **Outros modelos:** existem outros ofícios parecidos que viriam depois?
