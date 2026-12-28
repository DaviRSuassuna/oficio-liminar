# ALO · Assistente de Liminares e Ofícios

O ALO ajuda a montar o ofício da PGE-TO à SEFAZ sobre liminares de ICMS em microgeração. Ele lê abas do eproc e documentos em PDF pesquisável ou Word, mostra os campos para conferência e salva um novo arquivo Word a partir do modelo escolhido.

## Instalar

Abra o **Terminal** (ou o **PowerShell**) pelo Menu Iniciar, cole a linha abaixo e tecle Enter:

```powershell
irm https://github.com/DaviRSuassuna/oficio-liminar/releases/latest/download/instalar-web.ps1 | iex
```

Escolha a pasta e os atalhos (Área de Trabalho e Menu Iniciar). O instalador baixa o programa da última versão publicada, o Python oficial, se faltar, e as bibliotecas do programa, por isso precisa de internet. Não precisa de Git. A pasta instalada leva o código-fonte e a documentação.

O programa roda pelo Python oficial, que é assinado, porque o Controle Inteligente de Aplicativos do Windows 11 bloqueia executáveis sem assinatura, como os gerados pelo PyInstaller. Ele também bloqueia arquivos `.cmd` que vieram de um download, por isso a instalação é pelo comando acima.

**Por pendrive ou pasta da rede:** copie o `ALO.zip` por pendrive ou pasta da rede, extraia e dê dois cliques em `Instalar.cmd`. Se o zip foi baixado pelo navegador, antes de extrair clique com o botão direito nele, abra **Propriedades**, marque **Desbloquear** e clique em OK.

### Publicar uma versão

1. Atualize `__version__` em `repetitivo/__init__.py` e faça o commit.
2. Gere o zip: `git archive --format=zip --prefix="ALO/" -o "dist/ALO.zip" HEAD`.
3. No GitHub, crie uma release (Releases > Draft a new release) e anexe `dist/ALO.zip` e `scripts/instalar-web.ps1`, com esses nomes.
4. O comando de instalação sempre baixa a release mais recente.

**Atualizar:** rode o mesmo comando de instalação. O instalador encontra o ALO já instalado, mostra a versão e atualiza na mesma pasta. Se o programa estiver aberto, ele pede para fechar. Os modelos e as configurações continuam salvos.

Depois de instalado, adicione o modelo Word e escolha a aba pelo botão **Abrir Chrome eproc** ou clique em **Escolher documentos** (PDF ou Word, um ou vários). Confira os campos, escolha a pasta e clique em **Gerar ofício**. O ALO guarda uma cópia de cada modelo em `%APPDATA%\Repetitivo\modelos`, então o arquivo original pode ser apagado. Para mudar o texto de um modelo, edite o Word, adicione de novo e remova o antigo no lápis ao lado de **Modelos**. Veja o [manual do usuário](docs/manual-usuario.pdf) e o [guia de modelos](repetitivo/recursos/guia-modelos.pdf).

## Rodar pelo código

Na raiz do projeto, com Python 3 e Chrome instalados no Windows:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m repetitivo.app
```

Para testar com processos fictícios, rode `.venv\Scripts\python -m repetitivo.simulador` em outro terminal. Abra o app com `.venv\Scripts\python -m repetitivo.app --simulador`, clique em **Abrir Chrome eproc** e abra nesse Chrome um dos endereços mostrados no terminal do simulador. Atualize a lista de abas no app.

## Testar, gerar recursos e empacotar

```powershell
.venv\Scripts\python -m pytest tests -q -p no:cacheprovider
.venv\Scripts\python scripts/gerar_recursos.py
.venv\Scripts\python scripts/gerar_manual.py
.venv\Scripts\python scripts/empacotar.py
```

O teste de ponta a ponta e a geração do manual usam Chrome headless e portas locais. O executável sai em `dist/ALO.exe`.

## O que é cada coisa

| Caminho | Função |
|---|---|
| `AGENTS.md` | Instruções de trabalho no projeto. |
| `Instalar.cmd` | Abre o instalador a partir do zip extraído (pendrive ou rede). |
| `requirements.txt` | Dependências do projeto. |
| `repetitivo/` | Pacote do aplicativo. |
| `repetitivo/__init__.py` | Guarda a versão do programa. |
| `repetitivo/app.py` | Abre a janela, gerencia a configuração e expõe a API da interface. |
| `repetitivo/atalho.py` | Localiza e abre o Chrome e cria atalhos no Windows. |
| `repetitivo/eproc.py` | Lista abas e lê páginas, PDFs e documentos Word. |
| `repetitivo/extracao.py` | Identifica os campos do processo no texto. |
| `repetitivo/oficio.py` | Valida e preenche o modelo Word. |
| `repetitivo/simulador.py` | Serve processos fictícios para teste. |
| `repetitivo/interface/` | Arquivos da janela do aplicativo. |
| `repetitivo/interface/index.html` | Estrutura das telas e menus. |
| `repetitivo/interface/app.js` | Interações da janela e chamadas à API Python. |
| `repetitivo/interface/estilo.css` | Estilos da janela. |
| `repetitivo/recursos/` | Ícones, PDFs de ajuda e modelo de exemplo incluídos no executável. |
| `scripts/` | Ferramentas de manutenção e empacotamento. |
| `scripts/converter_modelo.py` | Converte o modelo legado para marcadores nomeados. |
| `scripts/gerar_recursos.py` | Gera ícones, guia de modelos, modelo de exemplo e decisões fictícias. |
| `scripts/gerar_manual.py` | Captura a interface e gera as duas cópias do manual. |
| `scripts/empacotar.py` | Gera o executável com PyInstaller. |
| `scripts/instalar.ps1` | Instala ou atualiza o programa com Python, atalhos e documentação. |
| `scripts/instalar-web.ps1` | Baixa o zip da última release e roda o instalador. |
| `simulador/` | Páginas HTML e decisões PDF fictícias. |
| `simulador/processo.html` | Página de detalhes do processo fictício. |
| `simulador/decisao-4.html` | Documento fictício do evento 4. |
| `simulador/decisao-10.html` | Decisão fictícia do evento 10. |
| `tests/` | Testes automatizados. |
| `tests/fixtures/` | Textos fictícios usados nos testes. |
| `tests/test_prototipo.py` | Testa extração e preenchimento do modelo legado. |
| `tests/test_simulador.py` | Testa o Chrome com o simulador e a geração do Word. |
| `tests/test_parte_f.py` | Testa a leitura de PDFs e o preenchimento de campos vazios. |
| `tests/test_parte_g.py` | Testa configuração, modelos e geração pela API. |
| `tests/test_parte_h.py` | Testa modelos com marcadores nomeados e recursos de ajuda. |
| `docs/` | Manual e documentação do projeto. |
| [docs/regras-negocio.md](docs/regras-negocio.md) | Regras de negócio, fontes e dúvidas. |
| [docs/specs/](docs/specs/) | Especificações do projeto. |
| `referencia/` | Material original de consulta. |
| `referencia/extracao_eproc_jp_original.py` | Script original do JP, guardado para consulta. |
| `dados-reais/` | Arquivos reais de teste, ignorados pelo Git. |

