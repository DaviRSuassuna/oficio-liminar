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
| D1 | Juízo e Comarca | "Órgão Julgador" da página, no formato "Juizo da 1ª Vara ... de <Cidade>". O ofício usa "Juízo da ..." e "Comarca de <Cidade>" | pagina, ref:62-76 |
| D2 | Autos | "Nº do processo" da página, formato CNJ `NNNNNNN-DD.AAAA.J.TR.OOOO` | pagina, ref:188-190 |
| D3 | Chave do processo | Não aparece na página impressa. Precisa clicar no ícone de chave do cabeçalho | pagina, ref:7, ref:253-277 |
| D4 | Autor e CPF | Coluna AUTOR de "Partes e Representantes", formato `NOME ( doc ) - Pessoa Física` | pagina, ref:154-173 |
| D5 | O réu (Estado do Tocantins) nunca entra como autor | pagina, ref:170 |
| D6 | Evento | Número do evento cuja documentação é a decisão DECDESPA1 (descrição "Decisão - Concessão - Liminar") | pagina, decisao (título "Evento 10 - DECDESPA1") |
| D7 | Dispositivo | Texto da decisão a partir de "III - DISPOSITIVO" | decisao, chat 27/11 09:52 |
| D8 | Unidade consumidora | Na decisão, "unidade consumidora nº NNN.NNN.NNN-NN" | decisao, chat 27/11 09:52 |
| D9 | Campo não encontrado fica "PREENCHER", para o JP completar | modelo, ref:313-324 |

## Modelo do ofício
| # | Regra | Fonte |
|---|---|---|
| M1 | O modelo Word tem 9 marcadores "PREENCHER", cada um inteiro num trecho de texto: juízo, comarca, autos, chave, autor, CPF, dispositivo, evento, UC | modelo |
| M2 | O programa preenche o próprio .docx, mantendo cabeçalho, rodapé, brasão e formatação | modelo |
| M3 | O modelo não tem classe da ação, e diz "CPF" (não "CPF/CNPJ"). O texto do script do JP difere do modelo nesses pontos | modelo, ref:27 |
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
| X7 | Testes usam os arquivos de `dados-reais/`, nunca versionados | Davi, 26/11 e 27/11 |

## Dúvidas
1. **Dispositivo:** transcrever o dispositivo inteiro (até "Intimem-se. Cumpra-se.", com custas e citação) ou só a parte da tutela (DEFIRO, abrangência da UC, DETERMINO a suspensão e o prazo à SEFAZ)?
2. **Classe da ação:** o JP pediu, mas o modelo não tem esse campo. Entra no ofício? Onde?
3. **CNPJ:** quando o autor for empresa, o texto vira "CNPJ"?
4. **Cabeçalho:** nº do ofício, SGD e data continuam manuais ou o programa preenche (data de hoje, por exemplo)?
5. **Várias decisões:** se o processo tiver mais de um DECDESP, usar o último ou o da liminar?
6. **Várias UCs:** o modelo diz "unidade(s)". Juntar todas, separadas por vírgula?
7. **Chave do processo:** onde exatamente fica o ícone? Um print da tela depois do clique resolve.
8. **Saída:** salvar o .docx em qual pasta e com qual nome (ex.: número dos autos)?
9. **Outros modelos:** existem outros ofícios parecidos que viriam depois?
