# Spec: protótipo eproc para ofício Word

Regras e decisões: `docs/regras-negocio.md` (citar os IDs D*, M*, X*).
Script de partida: `referencia/extracao_eproc_jp_original.py` (não executar, chegou corrompido pelo WhatsApp).

## Objetivo
Janela desktop que, com um clique, lê o processo aberto no Chrome do usuário (eproc TJTO 1º grau),
mostra os 9 campos para conferência e gera o .docx a partir do modelo Word, numa pasta escolhida.

## Estrutura
```
repetitivo/
  extracao.py   funções puras sobre texto (sem Playwright): juízo/comarca, autos, chave, autor+doc, dispositivo, UC
  eproc.py      Playwright via CDP 127.0.0.1:9222: achar aba do processo, clicar ícone da chave, achar o último DECDESP, número do evento, abrir a decisão, devolver textos
  oficio.py     preencher o modelo .docx e salvar
  app.py        janela tkinter
tests/
  fixtures/     textos SINTÉTICOS (nomes, CPF, UC e números inventados) com a mesma estrutura dos reais
requirements.txt  python-docx, playwright, pytest (versões instaladas no .venv)
```
Rodar: `.venv\Scripts\python -m repetitivo.app`. Testes: `.venv\Scripts\python -m pytest`.

## Requisitos
| # | Requisito | Regra |
|---|---|---|
| R1 | `extracao` extrai do texto da página: juízo ("Juízo da ...", com acento) e comarca ("Comarca de <Cidade>") a partir do Órgão Julgador; autos no formato CNJ; autor e documento da coluna AUTOR, ignorando ESTADO DO TOCANTINS; tipo do documento (CPF se 11 dígitos, CNPJ se 14) | D1, D2, D4, D5, X11 |
| R2 | `extracao` extrai da decisão o dispositivo: do texto após o título "DISPOSITIVO" (aceitar "III - DISPOSITIVO") até antes de "<Cidade>-TO, data certificada" ou "Documento eletrônico assinado". Remove linhas de URL, paginação "N/N", cabeçalho "Evento N - DECDESP..." e data/hora de impressão. Corrigir a regex corrompida (`(.)` era `(.*)`) | D7, X12, ref:193-237 |
| R3 | `extracao` extrai a UC da decisão ("unidade consumidora nº 123.456.789-00"); se houver várias distintas, junta com ", " | D8 |
| R4 | `extracao` extrai a chave do texto "Chave do processo" quando presente | D3 |
| R5 | Campo não encontrado vale `None` em `extracao` e aparece como "PREENCHER" no ofício | D9 |
| R6 | `oficio.preencher(modelo, campos, destino)` substitui os 9 marcadores "PREENCHER" do modelo, na ordem: juízo, comarca, autos, chave, autor, documento, dispositivo, evento, UC. Mantém a formatação dos trechos. Se o documento for CNPJ, troca "CPF" por "CNPJ" no trecho anterior ao marcador do documento. Falha com erro claro se o modelo não tiver exatamente 9 marcadores | M1, M2, X11 |
| R7 | Nome do arquivo: `Oficio - <autos>.docx` na pasta escolhida; não sobrescreve sem confirmar | X9 |
| R8 | `eproc` reaproveita a lógica do script do JP (seleção de aba, clique da chave, último DECDESP, evento da linha, popup da decisão) e devolve `(texto_pagina, dados_dom, texto_decisao, evento)`. Erros (Chrome sem porta 9222, sem aba do eproc, sem DECDESP) viram mensagens em português para a janela | D6, X3, X14 |
| R9 | `app` tem: escolha do arquivo modelo; botão "Ler processo"; os 9 campos editáveis (dispositivo em caixa de várias linhas); escolha da pasta; botão "Gerar ofício". A leitura não trava a janela (thread) | X5, X9 |
| R10 | Testes pytest cobrem R1 a R7 com fixtures sintéticas e um .docx de modelo criado no próprio teste. Um teste extra usa `dados-reais/` se existir (pula se não) | X7 |
| R11 | Nada de dado real em arquivo versionado. `dados-reais/` e `.venv/` já estão no .gitignore | AGENTS.md |
| R12 | Código simples e legível (será ensinado ao JP), sem dependências além das três, sem comentários óbvios | X1 |

## Fora do escopo
Classe da ação (X13), cabeçalho do ofício (X10), .exe com PyInstaller, outros modelos.

## Verificação
- `pytest` verde.
- Teste com `dados-reais/`: dispositivo começa em "Ante o exposto" e termina antes de "Gurupi-TO, data certificada"; UC e autos corretos; ofício gerado com 0 marcadores restantes exceto os campos não obtidos (chave, evento vêm do navegador).
- Leitura real no eproc: só na máquina do JP.
