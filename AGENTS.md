# AGENTS.md (RASCUNHO, aguardando aprovação)

## O que é
Automação para o JP (amigo do Davi): lê um processo aberto no eproc pelo Chrome e monta
um expediente padrão (ICMS sobre microgeração, contra o Estado do Tocantins). App desktop, só na máquina do JP.
O Davi constrói e depois ensina o JP a manter: código simples e legível pesa mais que esperteza.

## Stack (proposta, nada instalado ainda)
- Python 3 no Windows
- Playwright (`playwright.sync_api`), conectado ao Chrome por CDP na porta 9222
- Interface desktop: tkinter, empacotada com PyInstaller
- Word: a definir (ver Dúvidas em docs/regras-negocio.md)

## Comandos (a confirmar quando o projeto existir)
- Abrir o Chrome com depuração: `chrome.exe --remote-debugging-port=9222 --user-data-dir=<pasta>`
- Instalar: `pip install playwright`
- Rodar: `python extracao_eproc.py`

## Estrutura
- `referencia/extracao_eproc_jp_original.py`: script do JP como chegou pelo WhatsApp. Só para consulta, não executar.
- `docs/regras-negocio.md`: regras com fonte e dúvidas.

## Regras do projeto
- Processos têm nome, CPF/CNPJ e decisões judiciais: nunca versionar páginas reais, PDFs ou saídas com dados pessoais. Exemplos de teste precisam ser anonimizados.
- Sem login automático no eproc: o usuário faz login e o script só lê a aba aberta.
- Ver BRAIN: [[fluxo-claude-codex]], [[git-commits-pr]].
