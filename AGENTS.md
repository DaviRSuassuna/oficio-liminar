Siga integralmente D:\BRAIN\agentes\codex-global.md (leia com Get-Content -Encoding UTF8).

# AGENTS.md

O ALO (Assistente de Liminares e Ofícios) ajuda o JP a preencher o modelo Word da PGE-TO à SEFAZ com dados do eproc. O app roda no Windows. Priorize código simples de manter.

## Stack

Python 3, pywebview com Edge WebView2, Playwright com Chrome via CDP na porta 9222, pypdf, python-docx e PyInstaller em modo onefile.

## Comandos na raiz

- Instalar: `.venv\Scripts\python -m pip install -r requirements.txt`
- Rodar: `.venv\Scripts\python -m repetitivo.app`
- Simular: `.venv\Scripts\python -m repetitivo.simulador` e `.venv\Scripts\python -m repetitivo.app --simulador`
- Testar: `.venv\Scripts\python -m pytest tests -q -p no:cacheprovider`
- Empacotar: `.venv\Scripts\python scripts/empacotar.py`

## Estrutura e regras

- `repetitivo/` contém o app, a interface e os recursos. `simulador/` e `tests/` usam dados fictícios.
- `scripts/` gera recursos, manual e executável. `docs/` reúne regras, specs e manual.
- `referencia/extracao_eproc_jp_original.py` é só para consulta. Não execute.
- Guarde páginas, PDFs e saídas com dados pessoais em `dados-reais/`, fora do Git. Use exemplos fictícios nos testes.
- O usuário entra no eproc pelo Chrome. O app lê a aba aberta, sem login automático.
- Ver BRAIN: [[fluxo-claude-codex]] e [[git-commits-pr]].
