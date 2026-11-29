# Fluxo guiado do eproc ao SGD (RASCUNHO, não implementar)

Decisões da conversa com o Davi em 28/11/2026. Nada aqui foi implementado.
Retomar quando as perguntas abertas forem respondidas.

## Como o JP trabalha hoje

1. Pega os dados do processo no eproc.
2. No SGD, cadastra um documento de teste só para o sistema gerar o nº SGD.
   O nº do ofício já aparece antes, no campo IDENTIFICAÇÃO (ex.: 18407/2026/GAB - GERAL).
3. Coloca os dois números no ofício.
4. Volta ao SGD, edita o documento de teste com as informações verdadeiras e anexa o ofício.
5. Envia pela plataforma.

## Decisões

| # | Decisão |
|---|---|
| F1 | O programa vira um passo a passo. Cada passo termina quando o usuário clica em Avançar e é possível voltar a qualquer passo. |
| F2 | O programa **não depende do código do SGD**: não clica, não preenche e não anexa nada lá dentro, porque o governo muda as telas. No máximo lê o texto visível procurando os padrões de número. |
| F3 | Acompanhamento do eproc: o usuário marca a aba do processo e clica em Acompanhar. O programa relê as abas sempre que elas carregam ou mudam, enquanto o usuário navega. |
| F4 | Âncora: o número dos autos da aba marcada fica fixo. Abas de outro processo ou de outro evento (decisão que não é a da liminar) são ignoradas, com aviso. |
| F5 | No eproc vale o primeiro valor encontrado. O que o usuário editou à mão nunca é substituído. |
| F6 | O programa só olha as abas do eproc: não clica, não fecha aba e não mexe em aviso. |
| F7 | Chave do processo é manual: o usuário copia no eproc e cola no programa (botão Colar chave). O programa remove espaços e quebras e mostra o valor para conferir. Deixa de tentar clicar no ícone da chave (substitui X14). |
| F8 | Nº do ofício e nº SGD: o programa tenta ler sozinho do aviso ou de qualquer tela do SGD pelos padrões `NNNNN/AAAA/UNIDADE` e `AAAA/OOOOO/NNNNNN`. Se não conseguir, o campo fica esperando o usuário digitar ou colar. |
| F9 | Como o SGD não mostra o processo, só vale um número visto depois que o usuário entra no passo do SGD. Se aparecer outro número depois, vale o último e o anterior fica num histórico, para trocar com um clique. |
| F10 | Painéis do SGD (teste e final): o programa mostra os valores de cada campo com botão Copiar. O usuário cola, anexa e salva. |
| F11 | O programa gera o Word e o PDF do ofício e abre a pasta com o arquivo selecionado, pronto para arrastar para o SGD. |
| F12 | A prévia do ofício vai sendo preenchida ao vivo desde o primeiro passo. |
| F13 | Descartado: gravar o código das telas do SGD e preencher o SGD automaticamente. |

## Passos

| Passo | Programa | Usuário |
|---|---|---|
| 1. eproc | lê juízo, classe, autos, autor, CPF, evento, dispositivo e UC | abre o processo e a decisão |
| 2. Chave | limpa e confere | copia no eproc e cola |
| 3. SGD teste | painel com os valores para copiar e PDF de teste para anexar | cola, anexa e salva |
| 4. Nº SGD | lê do aviso ou da tela; senão espera | digita ou cola, se precisar |
| 5. Ofício | gera Word e PDF com os números e abre a pasta | confere a prévia |
| 6. SGD final | painel com os valores verdadeiros | edita, anexa o PDF e envia |

## Campos do cadastro no SGD (foto de 28/11)

| Campo | Valor na foto |
|---|---|
| Assunto* | vazio, muda a cada ofício |
| Data de abertura* | preenchida pelo SGD |
| Referência | vazio |
| Identificação* | sugerida pelo SGD (18407/2026/GAB - GERAL) |
| Espécie/tipo documental* | OFÍCIO |
| Classificação arquivística* | 091 - AÇÕES JUDICIAIS |
| Interessados* | SECRETARIA DA FAZENDA DO ESTADO DO TOCANTINS - SEFAZ |
| Palavras-chave | nenhuma |
| Prioridade* / Tipo de suporte* / Tipo de acesso* | BAIXA / DIGITAL / POR ONDE TRAMITOU |
| Resposta ao / Prazo resposta | vazios |
| Arquivo principal | PDF ou P7S |

## Ordem de entrega

- **Fase 1:** passos 1, 2, 4 e 5. Não depende das perguntas abaixo.
- **Fase 2:** painéis do SGD (passos 3 e 6), depois das respostas 1 e 2.

## Perguntas abertas

1. **Assunto:** exemplo do assunto do documento de teste e do assunto final, com dados trocados.
2. **Campos fixos:** OFÍCIO, 091 - AÇÕES JUDICIAIS, SEFAZ, BAIXA, DIGITAL e POR ONDE TRAMITOU são sempre esses? Se o SGD já vem assim, o painel não precisa mostrá-los. Algum ofício usa palavras-chave ou prazo de resposta?
3. **Arquivo de teste:** que arquivo o JP anexa no cadastro de teste? O cadastro salva sem arquivo?
4. **Ofício anexado:** PDF simples ou com assinatura digital (P7S, token)?
5. **Envio:** para onde é enviado e o que a tela de envio pede?
6. **UC:** ler só do DISPOSITIVO, com o texto todo como reserva (recomendado), ou do texto todo? Juntar várias UCs com ", ".
7. **Chave pela área de transferência:** o programa pode perceber quando o usuário copia algo com cara de chave e perguntar "usar como chave?". Precisa de um exemplo do formato da chave, com os caracteres trocados.
