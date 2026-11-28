#!/usr/bin/env python3
# -- coding: utf-8 --
"""
extracao_eproc.py

Fluxo:
1. Conecta ao Chrome já aberto por CDP (porta 9222).
2. Clica no ícone de chave no cabeçalho do processo para revelar 'Chave do processo'.
3. Extrai Juízo/Comarca, Classe da ação, Autos, Chave do processo, Autor e CPF/CNPJ.
4. Localiza a linha do último 'DECDESP', captura o nº do Evento e abre a decisão.
5. Extrai o Dispositivo completo e a Unidade Consumidora (UC) da decisão,
   preenche o modelo e copia para a área de transferência do Windows.
"""

from _future_ import annotations

import re
import subprocess
import sys
from typing import Dict, Optional

from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

CDP_URL = "http://127.0.0.1:9222"
TEMPO_POPUP_MS = 12000

MODELO_EXPEDIENTE = """Após cordiais cumprimentos, sirvo-me do presente expediente para informar a Vossa Excelência acerca da decisão proferida pelo {juizo}, {comarca}, Autos nº {autos} ({classe_acao}), chave do processo nº {chave}, proposta por {autor}, inscrito no CPF/CNPJ sob o nº {cpf_cnpj}, em face do Estado do Tocantins, e solicitar o cumprimento, conforme transcrição a seguir:

DISPOSITIVO
{dispositivo} .


Desta feita, solicito o cumprimento do dispositivo acima transcrito, da decisão contida no evento {evento} (vide anexo), que defere a tutela de urgência, determinando suspensão da cobrança do ICMS sobre a energia elétrica injetada e compensada (excedente), inclusive sobre os encargos de rede, proveniente do sistema de microgeração vinculado à(s) unidade(s) consumidora(s) nº {uc}."""


def normalizar_texto(texto: str) -> str:
    """Preserva parágrafos, removendo excesso de linhas vazias e espaços."""
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    linhas = [linha.rstrip() for linha in texto.split("\n")]
    resultado: list[str] = []
    vazias = 0

    for linha in linhas:
        if linha.strip():
            resultado.append(linha)
            vazias = 0
        else:
            vazias += 1
            if vazias <= 1:
                resultado.append("")

    return "\n".join(resultado).strip()


def limpar_valor(valor: Optional[str]) -> Optional[str]:
    if not valor:
        return None
    limpo = re.sub(r"\s+", " ", valor).strip(" \t\r\n.,;:-")
    return limpo or None


def separar_juizo_comarca(orgao_julgador: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    orgao = limpar_valor(orgao_julgador)
    if not orgao:
        return None, None

    orgao = re.sub(r"(?i)^juizo\b", "Juízo", orgao)

    m = re.match(r"^(.*?)\s+de\s+([A-ZÀ-Ú][A-Za-zÀ-ú\s'-]+)$", orgao)
    if m:
        juizo = limpar_valor(m.group(1))
        cidade = limpar_valor(m.group(2))
        if juizo and cidade:
            return juizo, f"Comarca de {cidade}"

    return orgao, None


def extrair_dados_dom_processo(pagina: Page) -> Dict[str, Optional[str]]:
    dados = pagina.evaluate(
        """() => {
            const limpar = (s) => (s || '').replace(/\\s+/g, ' ').trim();

            let autos = null;
            const elNum = document.querySelector('#txtNumProcesso, [id*="NumProcesso"]');
            if (elNum) autos = limpar(elNum.innerText);

            let orgao = null;
            const elOrgao = document.querySelector('#txtOrgaoJulgador, [id*="OrgaoJulgador"]');
            if (elOrgao) {
                orgao = limpar(elOrgao.innerText);
            } else {
                const labels = Array.from(document.querySelectorAll('label, td, th, span, div'));
                for (const lb of labels) {
                    if (/^Órgão\\s+Julgador\\s*:?$/i.test(limpar(lb.innerText))) {
                        const prox = lb.nextElementSibling || (lb.parentElement && lb.parentElement.nextElementSibling);
                        if (prox && limpar(prox.innerText)) {
                            orgao = limpar(prox.innerText);
                            break;
                        }
                    }
                }
            }

            let classeAcao = null;
            const elClasse = document.querySelector('#txtClasse, [id*="Classe"]');
            if (elClasse && limpar(elClasse.innerText)) {
                classeAcao = limpar(elClasse.innerText);
            }

            let autorBloco = null;
            const tabelas = Array.from(document.querySelectorAll('table'));
            for (const tab of tabelas) {
                const headers = Array.from(tab.querySelectorAll('th')).map(th => limpar(th.innerText).toUpperCase());
                const idxAutor = headers.findIndex(h => h === 'AUTOR' || h.startsWith('AUTOR'));
                if (idxAutor !== -1) {
                    const linhas = Array.from(tab.querySelectorAll('tr'));
                    for (const tr of linhas) {
                        const tds = tr.querySelectorAll('td');
                        if (tds.length > idxAutor && limpar(tds[idxAutor].innerText)) {
                            autorBloco = limpar(tds[idxAutor].innerText);
                            break;
                        }
                    }
                    if (autorBloco) break;
                }
            }

            return { autos, orgao, classeAcao, autorBloco };
        }"""
    )
    return dados or {}


def identificar_classe_acao(classe_dom: Optional[str], texto: str) -> Optional[str]:
    if classe_dom:
        c = limpar_valor(classe_dom)
        if c and len(c) <= 120:
            return c

    padroes = [
        r"(?im)Classe\s+da\s+[aAç][aã]o\s*:?\s*\n?\s*([^\n\r]+)",
        r"(?im)^(PROCEDIMENTO\s+COMUM\s+C[ÍI]VEL|PROCEDIMENTO\s+DO\s+JUIZADO\s+ESPECIAL\s+C[ÍI]VEL|MANDADO\s+DE\s+SEGURAN[ÇC]A|EXECU[ÇC][ÃA]O\s+FISCAL)\b",
    ]
    for padrao in padroes:
        m = re.search(padrao, texto)
        if m:
            valor = limpar_valor(m.group(1))
            if valor:
                return valor.title() if valor.isupper() else valor
    return None


def parsear_autor_e_documento(
    bloco_autor: Optional[str], texto_pagina: str
) -> tuple[Optional[str], Optional[str]]:
    fontes = [bloco_autor or "", texto_pagina]
    padrao_eproc = re.compile(
        r"([A-ZÀ-Ú0-9][A-ZÀ-Ú0-9\s.&'/-]{2,}?)\s*\(\s*(\d{3}\.\d{3}\.\d{3}-\d{2}|\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})\s*\)\s*-\s*Pessoa\s+(?:Física|Jurídica)",
        re.IGNORECASE,
    )

    for fonte in fontes:
        if not fonte:
            continue
        m = padrao_eproc.search(fonte)
        if m:
            nome = limpar_valor(m.group(1))
            doc = limpar_valor(m.group(2))
            if nome and "ESTADO DO TOCANTINS" not in nome.upper():
                return nome, doc

    return None, None


def identificar_chave(texto: str) -> Optional[str]:
    padroes = [
        r"(?i)chave\s+do\s+processo\s*[:\-–—]?\s*([A-Z0-9][A-Z0-9.\-/]{3,})",
        r"(?i)chave\s+do\s+processo[^\n\r]{0,40}?([A-Z0-9]{5,})",
    ]
    for padrao in padroes:
        encontrado = re.search(padrao, texto)
        if encontrado:
            return limpar_valor(encontrado.group(1))
    return None


def identificar_autos(texto: str) -> Optional[str]:
    encontrado = re.search(r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b", texto)
    return limpar_valor(encontrado.group(0)) if encontrado else None


def identificar_dispositivo(texto_decisao: str) -> Optional[str]:
    """
    Extrai o conteúdo do dispositivo da decisão até a assinatura/encerramento,
    removendo cabeçalhos de página e rodapés de URL/assinatura quando presentes.
    """
    if not texto_decisao:
        return None

    m_inicio = re.search(r"(?is)(?:^|\n)\s*(?:III\s*-\s*)?DISPOSITIVO\b\s*[:\-]?\s*\n?(.*)", texto_decisao)
    if not m_inicio:
        m_inicio = re.search(
            r"(?is)\b(?:ante o exposto|diante do exposto|isto posto)\b[,\s:;-](.)",
            texto_decisao,
        )
    if not m_inicio:
        return None

    corpo = m_inicio.group(1)

    # Corta antes da assinatura eletrônica ou data/local final da decisão
    m_fim = re.search(
        r"(?is)\n\s*(?:[A-ZÀ-Ú][A-Za-zÀ-ú\s'-]+-TO,\s*data\s+certificada|Documento\s+eletr[oô]nico\s+assinado\s+por|Informações\s+adicionais\s+da\s+assinatura)",
        corpo,
    )
    if m_fim:
        corpo = corpo[: m_fim.start()]

    # Remove linhas repetidas de rodapé/cabeçalho do PDF do eproc
    linhas_limpas = []
    for linha in corpo.splitlines():
        l = linha.strip()
        if not l:
            continue
        if re.match(r"^\d+/\d+$", l):
            continue
        if re.match(r"^Evento\s+\d+\s*-?\s*DECDESP", l, re.I):
            continue
        if re.match(r"^https?://", l, re.I):
            continue
        if re.match(r"^\d{2}/\d{2}/\d{2},\s*\d{2}:\d{2}$", l):
            continue
        linhas_limpas.append(l)

    trecho = limpar_valor(" ".join(linhas_limpas))
    return trecho.rstrip(".") if trecho else None


def identificar_uc(texto: str) -> Optional[str]:
    """Busca unidade consumidora (UC), incluindo formatos como 000.000.000-00."""
    padroes = [
        r"(?i)\bunidade\s+consumidora\s*(?:\(?\s*uc\s*\)?)?\s*(?:n[ºo°]|n\.?|número)?\s*[:\-]?\s*([0-9][0-9.\-/]{4,24})",
        r"(?i)\buc\s*(?:n[ºo°]|n\.?|número)?\s*[:\-]?\s*([0-9][0-9.\-/]{4,24})",
    ]
    for padrao in padroes:
        m = re.search(padrao, texto)
        if m:
            return limpar_valor(m.group(1))
    return None


def clicar_icone_chave_e_revelar(pagina: Page) -> None:
    seletores_candidatos = [
        "a[title*='chave' i]",
        "button[title*='chave' i]",
        "img[title*='chave' i]",
        "img[alt*='chave' i]",
        "img[src*='chave' i]",
        "a[onclick*='chave' i]",
        "[id*='chave' i] a, [id*='chave' i] button, [id*='chave' i] img",
        "span[title*='chave' i], i[title*='chave' i]",
    ]

    for seletor in seletores_candidatos:
        loc: Locator = pagina.locator(seletor).filter(visible=True)
        if loc.count() > 0:
            alvo = loc.first
            alvo.scroll_into_view_if_needed()
            alvo.click()
            try:
                pagina.get_by_text(re.compile(r"chave\s+do\s+processo", re.I)).first.wait_for(
                    state="visible", timeout=4000
                )
            except PlaywrightTimeoutError:
                pagina.wait_for_timeout(800)
            return


def extrair_numero_evento_da_linha(alvo_decdesp: Locator) -> Optional[str]:
    try:
        linha = alvo_decdesp.locator("xpath=ancestor::tr[1]")
        if linha.count() > 0:
            primeira_celula = linha.locator("td").first.inner_text(timeout=2000)
            m = re.search(r"\b(\d{1,8})\b", primeira_celula or "")
            if m:
                return m.group(1)
    except Exception:
        pass
    return None


def preencher_modelo(
    texto_processo: str,
    texto_decisao: str,
    dados_dom: Dict[str, Optional[str]],
    evento_linha: Optional[str],
) -> str:
    combinado = f"{texto_processo}\n\n{texto_decisao}"

    orgao = dados_dom.get("orgao")
    if not orgao:
        m_orgao = re.search(r"(?i)Órgão\s+Julgador\s*:?\s*\n?\s*([^\n\r]+)", texto_processo)
        if m_orgao:
            orgao = m_orgao.group(1)

    juizo, comarca = separar_juizo_comarca(orgao)
    autos = limpar_valor(dados_dom.get("autos")) or identificar_autos(combinado)
    classe_acao = identificar_classe_acao(dados_dom.get("classeAcao"), combinado)
    chave = identificar_chave(combinado)
    autor, cpf_cnpj = parsear_autor_e_documento(dados_dom.get("autorBloco"), texto_processo)

    campos: Dict[str, str] = {
        "juizo": juizo or "PREENCHER",
        "comarca": comarca or "PREENCHER",
        "autos": autos or "PREENCHER",
        "classe_acao": classe_acao or "PREENCHER",
        "chave": chave or "PREENCHER",
        "autor": autor or "PREENCHER",
        "cpf_cnpj": cpf_cnpj or "PREENCHER",
        "dispositivo": identificar_dispositivo(texto_decisao) or "PREENCHER",
        "evento": evento_linha or "PREENCHER",
        "uc": identificar_uc(combinado) or "PREENCHER",
    }

    texto_preenchido = MODELO_EXPEDIENTE.format(**campos)
    texto_preenchido = re.sub(r"\.\s*\.$", ".", texto_preenchido)
    return texto_preenchido


def copiar_para_area_transferencia(texto: str) -> None:
    try:
        import tkinter as tk

        raiz = tk.Tk()
        raiz.withdraw()
        raiz.clipboard_clear()
        raiz.clipboard_append(texto)
        raiz.update()
        raiz.destroy()
        return
    except Exception:
        pass

    if sys.platform == "win32":
        subprocess.run(
            ["clip"],
            input=texto,
            text=True,
            encoding="utf-16le",
            check=True,
        )
        return

    raise RuntimeError("Não foi possível copiar para a área de transferência neste sistema.")


def selecionar_aba_processo(paginas: list[Page]) -> Page:
    for pagina in reversed(paginas):
        try:
            url = pagina.url.lower()
            if "eproc" in url and "processo_selecionar" in url:
                return pagina
        except Exception:
            continue

    for pagina in reversed(paginas):
        try:
            if "eproc" in pagina.url.lower():
                return pagina
        except Exception:
            continue

    return paginas[-1]


def extrair_texto_seguro(pagina: Page) -> str:
    try:
        pagina.wait_for_load_state("domcontentloaded", timeout=TEMPO_POPUP_MS)
    except PlaywrightTimeoutError:
        pass

    try:
        bruto = pagina.locator("body").inner_text(timeout=5000)
    except Exception:
        bruto = pagina.evaluate("() => document.body ? document.body.innerText : ''")

    return normalizar_texto(bruto or "")


def executar() -> None:
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(CDP_URL)

        if not browser.contexts:
            raise RuntimeError("Nenhum contexto do Chrome encontrado na porta CDP.")

        contexto = browser.contexts[0]
        if not contexto.pages:
            raise RuntimeError("Nenhuma aba aberta no Chrome.")

        pagina_processo = selecionar_aba_processo(contexto.pages)
        pagina_processo.bring_to_front()

        clicar_icone_chave_e_revelar(pagina_processo)

        dados_dom = extrair_dados_dom_processo(pagina_processo)
        texto_processo = extrair_texto_seguro(pagina_processo)

        localizador_decdesp = pagina_processo.get_by_text("DECDESP", exact=False)
        total_ocorrencias = localizador_decdesp.count()
        if total_ocorrencias == 0:
            raise RuntimeError('Texto "DECDESP" não encontrado na aba do processo.')

        alvo = localizador_decdesp.nth(total_ocorrencias - 1)
        evento_linha = extrair_numero_evento_da_linha(alvo)
        alvo.scroll_into_view_if_needed()

        pagina_decisao: Optional[Page] = None
        try:
            with contexto.expect_page(timeout=TEMPO_POPUP_MS) as nova_pagina_info:
                alvo.click()
            pagina_decisao = nova_pagina_info.value
        except PlaywrightTimeoutError:
            pagina_decisao = pagina_processo

        texto_decisao = (
            extrair_texto_seguro(pagina_decisao)
            if pagina_decisao is not pagina_processo
            else ""
        )

        resultado_final = preencher_modelo(
            texto_processo=texto_processo,
            texto_decisao=texto_decisao,
            dados_dom=dados_dom,
            evento_linha=evento_linha,
        )
        copiar_para_area_transferencia(resultado_final)
        print("Expediente montado e copiado para a área de transferência.")


if _name_ == "_main_":
    executar()
