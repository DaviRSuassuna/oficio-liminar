import re
from contextlib import contextmanager
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, sync_playwright

from .extracao import identificar_autos


CDP_URL = "http://127.0.0.1:9222"
E_PROC_HOST = "eproc1.tjto.jus.br"
SELETORES_CHAVE = (
    "a[title*='chave' i], button[title*='chave' i], img[title*='chave' i], "
    "img[alt*='chave' i], img[src*='chave' i], a[onclick*='chave' i], "
    "[id*='chave' i] :is(a, button, img), :is(span, i)[title*='chave' i]"
)


SEM_ABAS = "Abra os detalhes do processo em uma aba do eproc TJTO de 1º grau."


@dataclass(frozen=True)
class AbaProcesso:
    id: str
    numero: str | None
    titulo: str


def paginas_de_processo(paginas, host):
    outras = []
    for pagina in reversed(paginas):
        url = urlsplit(pagina.url)
        if url.hostname != host or not url.path.startswith("/eprocV2_prod_1grau/"):
            continue
        if "processo_selecionar" in url.query:
            yield pagina
        else:
            outras.append(pagina)
    for pagina in outras:
        if pagina.get_by_text("Órgão Julgador", exact=False).count():
            yield pagina


def selecionar_aba(paginas, host=E_PROC_HOST):
    pagina = next(paginas_de_processo(paginas, host), None)
    if pagina is None:
        raise RuntimeError(SEM_ABAS)
    return pagina


def identificar_aba(pagina):
    sessao = pagina.context.new_cdp_session(pagina)
    try:
        return sessao.send("Target.getTargetInfo")["targetInfo"]["targetId"]
    finally:
        sessao.detach()


def numero_da_aba(pagina):
    parametros = parse_qs(urlsplit(pagina.url).query)
    numero = parametros.get("num_processo", [""])[0]
    partes = re.fullmatch(r"(\d{7})(\d{2})(\d{4})(\d)(\d{2})(\d{4})", numero)
    if partes:
        return "{}-{}.{}.{}.{}.{}".format(*partes.groups())
    return identificar_autos(numero) or identificar_autos(
        pagina.locator("body").inner_text(timeout=5000)
    )


def listar_abas(host=E_PROC_HOST):
    with conectar_chrome() as navegador:
        paginas = [pagina for contexto in navegador.contexts for pagina in contexto.pages]
        try:
            return [
                AbaProcesso(identificar_aba(pagina), numero_da_aba(pagina), pagina.title())
                for pagina in paginas_de_processo(paginas, host)
            ]
        except Error:
            raise RuntimeError(
                "Não foi possível listar as abas do eproc. Atualize as abas."
            ) from None


def revelar_chave(pagina):
    icone = pagina.locator(SELETORES_CHAVE).filter(visible=True).first
    if icone.count():
        try:
            icone.click(timeout=3000)
            pagina.get_by_text(re.compile(r"chave\s+do\s+processo", re.I)).first.wait_for(
                state="visible", timeout=4000
            )
        except Error:
            return


def dados_do_processo(pagina):
    return pagina.evaluate(r"""() => {
        const texto = (el) => el?.innerText.trim() || null;
        const autos = texto(document.querySelector('#txtNumProcesso, [id*="NumProcesso"]'));
        const orgao = texto(document.querySelector('#txtOrgaoJulgador, [id*="OrgaoJulgador"]'));
        let autorBloco = null;
        for (const tabela of document.querySelectorAll('table')) {
            const cabecalhos = [...tabela.querySelectorAll('th')];
            const autor = cabecalhos.findIndex(th => /^AUTOR\b/i.test(texto(th) || ''));
            if (autor < 0) continue;
            for (const linha of tabela.rows) {
                const celula = linha.cells[autor];
                if (celula?.tagName === 'TD' && texto(celula)) {
                    autorBloco = texto(celula);
                    break;
                }
            }
            if (autorBloco) break;
        }
        return { autos, orgao, autorBloco };
    }""")


@contextmanager
def conectar_chrome():
    with sync_playwright() as playwright:
        try:
            navegador = playwright.chromium.connect_over_cdp(CDP_URL, timeout=5000)
        except Error:
            raise RuntimeError("Abra o Chrome com depuração remota na porta 9222.") from None

        yield navegador


def ler_processo(host=E_PROC_HOST, aba=None):
    with conectar_chrome() as navegador:
        try:
            paginas = [pagina for contexto in navegador.contexts for pagina in contexto.pages]
            if aba is None:
                pagina = selecionar_aba(paginas, host)
            else:
                pagina = next(
                    (pagina for pagina in paginas_de_processo(paginas, host)
                     if identificar_aba(pagina) == aba),
                    None,
                )
                if pagina is None:
                    raise RuntimeError("A aba selecionada saiu dos detalhes do processo. Atualize as abas.")
            revelar_chave(pagina)
            dados_dom = dados_do_processo(pagina)
            texto_pagina = pagina.locator("body").inner_text(timeout=5000)
            alvo = pagina.get_by_text(re.compile(r"^\s*DECDESP\w*\s*$", re.I)).last
            if not alvo.count():
                raise RuntimeError("Nenhuma decisão DECDESP foi encontrada na aba do processo.")

            celula = alvo.locator("xpath=ancestor::tr[1]").locator("td").first
            evento = None
            if celula.count():
                numero = re.match(r"\s*(\d{1,8})\b", celula.inner_text(timeout=2000))
                evento = numero[1] if numero else None

            with pagina.expect_popup(timeout=12000) as popup:
                alvo.click(timeout=5000)
            decisao = popup.value
            try:
                decisao.wait_for_load_state("domcontentloaded", timeout=12000)
                texto_decisao = decisao.locator("body").inner_text(timeout=5000)
            finally:
                decisao.close()
            return texto_pagina, dados_dom, texto_decisao, evento
        except Error:
            raise RuntimeError("Não foi possível ler o processo ou abrir a decisão no eproc.") from None

