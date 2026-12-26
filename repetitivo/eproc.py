import re
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO
from threading import Event, Thread
from urllib.parse import parse_qs, urlsplit
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.table import Table
from lxml.etree import XMLSyntaxError
from playwright.sync_api import Error, TimeoutError as PlaywrightTimeout, sync_playwright
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .extracao import classificar_texto_pdf, extrair_sgd, identificar_autos, ler_aviso_sgd, ler_numeros_sgd


CDP_URL = "http://127.0.0.1:9222"
E_PROC_HOST = "eproc1.tjto.jus.br"
SGD_HOST = "sgd.to.gov.br"
PASTA_EPROC = "/eprocV2_prod_1grau/"
VISUALIZADOR_PDF = "mhjfbmdgcfjbbpaeojofohoefgiehjai"
SELETORES_CHAVE = (
    "a[title*='chave' i], button[title*='chave' i], img[title*='chave' i], "
    "img[alt*='chave' i], img[src*='chave' i], a[onclick*='chave' i], "
    "[id*='chave' i] :is(a, button, img), :is(span, i)[title*='chave' i]"
)


ABA_SEM_PROCESSO = "A aba selecionada não é página de processo, decisão do eproc nem SGD."
SEM_ABAS = "Abra os detalhes do processo em uma aba do eproc TJTO de 1º grau."


@dataclass(frozen=True)
class AbaProcesso:
    id: str
    numero: str | None
    titulo: str
    dominio: str
    eh_processo: bool
    eh_pdf: bool = False
    eh_decisao: bool = False
    eh_sgd: bool = False

    @property
    def rotulo(self):
        if self.eh_pdf:
            return f"[PDF] {self.titulo} ({self.dominio})"
        if self.eh_processo:
            return f"{self.numero or 'Número indisponível'} - {self.titulo}"
        if self.eh_decisao:
            return f"[Decisão] {self.titulo}"
        if self.eh_sgd:
            return f"[SGD] {self.titulo}"
        return f"{self.titulo} ({self.dominio})"


def paginas_de_processo(paginas, host):
    outras = []
    for pagina in reversed(paginas):
        url = urlsplit(pagina.url)
        if url.hostname != host or not url.path.startswith(PASTA_EPROC):
            continue
        if "processo_selecionar" in url.query:
            yield pagina
        elif "acessar_documento" not in url.query:
            outras.append(pagina)
    for pagina in outras:
        if pagina.get_by_text("Órgão Julgador", exact=False).count():
            yield pagina


def eh_decisao(pagina, host):
    # Documento do eproc aberto em HTML, como "Evento 10 - DECDESPA1".
    url = urlsplit(pagina.url)
    return (url.hostname == host and url.path.startswith(PASTA_EPROC)
            and "acessar_documento" in url.query)


def eh_sgd(pagina, host):
    url = urlsplit(pagina.url)
    nome = url.hostname or ""
    if nome == SGD_HOST or nome.endswith("." + SGD_HOST):
        return True
    # No simulador, o SGD fictício fica no mesmo servidor, em /sgd.
    return host != E_PROC_HOST and nome == host and url.path.startswith("/sgd")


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


def url_do_pdf(pagina):
    url = urlsplit(pagina.url)
    if url.hostname == VISUALIZADOR_PDF:
        origem = parse_qs(url.query).get("src", [""])[0]
        return origem if urlsplit(origem).scheme in ("http", "https") else None
    if url.scheme not in ("http", "https"):
        return None
    if url.path.lower().endswith(".pdf"):
        return pagina.url
    try:
        eh_pdf = pagina.evaluate("""() =>
            document.contentType === 'application/pdf' ||
            (document.body?.children.length === 1 &&
             document.body.firstElementChild.matches('embed[type="application/pdf"]'))
        """)
    except Error:
        return None
    return pagina.url if eh_pdf else None


def inspecionar_pdf(conteudo):
    try:
        pdf = PdfReader(BytesIO(conteudo))
        texto = "\n\n".join(pagina.extract_text().strip() for pagina in pdf.pages)
        titulo = pdf.metadata.title if pdf.metadata else ""
    except (PyPdfError, ValueError, OSError) as erro:
        raise RuntimeError("Não foi possível extrair o texto do PDF.") from erro
    return texto, titulo or "", len(pdf.pages)


def extrair_texto_pdf(conteudo):
    texto, titulo, _ = inspecionar_pdf(conteudo)
    if not texto.strip():
        raise RuntimeError("O PDF não contém texto selecionável.")
    return texto, titulo


def textos_word(bloco):
    """Texto do corpo do Word na ordem em que aparece, incluindo as tabelas."""
    for item in bloco.iter_inner_content():
        if isinstance(item, Table):
            for linha in item.rows:
                celulas = {celula._tc: celula for celula in linha.cells}  # As mescladas se repetem.
                yield "\t".join("\n".join(textos_word(celula)) for celula in celulas.values())
        else:
            yield item.text


def inspecionar_word(conteudo):
    try:
        documento = Document(BytesIO(conteudo))
        return "\n".join(textos_word(documento)), documento.core_properties.title or ""
    except (PackageNotFoundError, BadZipFile, XMLSyntaxError, KeyError, ValueError) as erro:
        raise RuntimeError("Não foi possível extrair o texto do Word.") from erro


def ler_documento_local(caminho):
    """Dados do PDF ou Word para a tela e o texto classificado; None se não houver texto."""
    conteudo = caminho.read_bytes()
    if caminho.suffix.lower() == ".docx":
        (texto, titulo), paginas = inspecionar_word(conteudo), None
    else:
        texto, titulo, paginas = inspecionar_pdf(conteudo)
    dados = {
        "caminho": str(caminho), "nome": caminho.name, "paginas": paginas,
        "pesquisavel": bool(texto.strip()),
    }
    return dados, classificar_texto_pdf(texto, titulo) if dados["pesquisavel"] else None


def ler_pdf(pagina, url):
    resposta = pagina.context.request.get(url, timeout=12000)
    try:
        if not resposta.ok:
            raise RuntimeError(f"Não foi possível baixar o PDF (HTTP {resposta.status}).")
        texto, titulo_pdf = extrair_texto_pdf(resposta.body())
    finally:
        resposta.dispose()
    titulo_aba = pagina.title().strip()
    if re.match(r"(?i)^Evento\s+\d+\s*[-–—]", titulo_aba):
        titulo_pdf = titulo_aba
    return classificar_texto_pdf(texto, titulo_pdf)


def listar_abas(host=E_PROC_HOST):
    with conectar_chrome(host) as navegador:
        paginas = [pagina for contexto in navegador.contexts for pagina in contexto.pages]
        try:
            pdfs = {pagina for pagina in paginas if url_do_pdf(pagina)}
            processos = list(paginas_de_processo(
                [pagina for pagina in paginas if pagina not in pdfs], host
            ))
            decisoes = [p for p in paginas if p not in pdfs and eh_decisao(p, host)]
            sgds = [p for p in paginas if eh_sgd(p, host)]
            uteis = processos + decisoes + [p for p in paginas if p in pdfs] + sgds
            abas = []
            for pagina in uteis + [p for p in paginas if p not in uteis]:
                eh_processo = pagina in processos
                url = urlsplit(pagina.url)
                abas.append(AbaProcesso(
                    identificar_aba(pagina),
                    numero_da_aba(pagina) if eh_processo else None,
                    pagina.title() or "Sem título",
                    url.hostname or url.scheme or "sem domínio",
                    eh_processo,
                    pagina in pdfs,
                    pagina in decisoes,
                    pagina in sgds,
                ))
            return abas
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
        // O eproc usa lblX para o rótulo e txtX para o valor. Um seletor [id*="X"]
        // pega o rótulo primeiro, por isso o txt vem antes e o lbl fica de fora.
        const campo = (nome, rotulo) => {
            const el = document.getElementById('txt' + nome) ||
                [...document.querySelectorAll(`[id*="${nome}"]`)]
                    .find(el => !/^lbl/i.test(el.id) && texto(el) && !rotulo.test(texto(el)));
            if (texto(el)) return texto(el);
            for (const r of document.querySelectorAll('label, dt, th, td, span, b')) {
                if (rotulo.test(texto(r) || '')) {
                    const valor = r.nextElementSibling;
                    if (valor && texto(valor)) return texto(valor);
                }
            }
            return null;
        };
        const autos = campo('NumProcesso', /^N(º|o)?\.?\s*do\s+processo\s*:?$/i);
        const orgao = campo('OrgaoJulgador', /^Órgão\s+Julgador\s*:?$/i);
        const classe = campo('Classe', /^Classe(\s+da\s+a[cç][aã]o)?\s*:?$/i);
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
        return { autos, orgao, classe, autorBloco };
    }""")


def texto_da_aba(pagina):
    # O documento pode vir dentro de um iframe; junta o texto de todos os quadros.
    textos = []
    for quadro in pagina.frames:
        try:
            textos.append(quadro.locator("body").inner_text(timeout=5000))
        except Error:
            continue
    return "\n".join(texto for texto in textos if texto.strip())


def ler_decisao(pagina):
    texto = texto_da_aba(pagina)
    if not texto.strip():
        raise RuntimeError("A aba da decisão está vazia. Espere carregar e tente de novo.")
    return classificar_texto_pdf(texto, pagina.title())


def ler_sgd(pagina):
    # A sugestão do nº do ofício fica no valor do campo, fora do innerText.
    campos = pagina.evaluate(r"""() => {
        const limpar = valor => (valor || '').replace(/\s+/g, ' ').trim();
        const rotulo = campo => {
            if (campo.id) {
                const ligado = document.querySelector(`label[for="${CSS.escape(campo.id)}"]`);
                if (ligado) return limpar(ligado.innerText);
            }
            let bloco = campo.parentElement;
            for (let nivel = 0; bloco && nivel < 4; nivel++, bloco = bloco.parentElement) {
                const encontrado = bloco.querySelector('label');
                if (encontrado) return limpar(encontrado.innerText);
            }
            return limpar(campo.getAttribute('aria-label') || campo.placeholder || campo.name);
        };
        return [...document.querySelectorAll('input, textarea, select')].map(campo => ({
            rotulo: rotulo(campo),
            valor: limpar(campo.tagName === 'SELECT' ? campo.selectedOptions[0]?.text : campo.value),
        })).filter(campo => campo.valor);
    }""")
    # Telas depois do cadastro mostram o nº do documento e a identificação no texto.
    numeros = ler_numeros_sgd(texto_da_aba(pagina))
    numeros.pop("conferir", None)
    return numeros or extrair_sgd(campos)


def texto_dialogo_sgd(dialogo, host):
    pagina = dialogo.page
    if dialogo.type == "alert" and pagina is not None and eh_sgd(pagina, host):
        return dialogo.message
    return ""


class ObservadorSGD:
    def __init__(self, host=E_PROC_HOST):
        self._host = host
        self._parar = Event()
        self.conectado = Event()
        self._thread = Thread(target=self._observar, daemon=True)
        self._ultimo = (0, "")

    def iniciar(self):
        self._thread.start()

    def parar(self):
        self._parar.set()
        self._thread.join(timeout=6)

    def ultimo_aviso(self, ano_esperado=None):
        versao, texto = self._ultimo
        if texto:
            return {"versao": versao, **ler_aviso_sgd(texto, ano_esperado)}
        return {}

    def _receber(self, dialogo):
        texto = texto_dialogo_sgd(dialogo, self._host)
        if ler_aviso_sgd(texto):
            self._ultimo = (self._ultimo[0] + 1, texto)

    def _observar(self):
        while not self._parar.is_set():
            try:
                with sync_playwright() as playwright:
                    navegador = playwright.chromium.connect_over_cdp(CDP_URL, timeout=5000, no_defaults=True)
                    # O ouvinte do contexto também cobre abas abertas depois da conexão.
                    contexto = navegador.contexts[0]
                    contexto.on("dialog", self._receber)
                    self.conectado.set()
                    while navegador.is_connected() and not self._parar.is_set():
                        try:
                            contexto.wait_for_event("close", timeout=1000)
                        except PlaywrightTimeout:
                            pass
            except Error:
                pass
            finally:
                self.conectado.clear()
            self._parar.wait(3)


@contextmanager
def conectar_chrome(host=E_PROC_HOST):
    def preservar_aviso(dialogo):
        if ler_aviso_sgd(texto_dialogo_sgd(dialogo, host)):
            return
        if dialogo.type == "beforeunload":
            dialogo.accept()
        else:
            dialogo.dismiss()

    with sync_playwright() as playwright:
        try:
            navegador = playwright.chromium.connect_over_cdp(CDP_URL, timeout=5000)
        except Error as erro:
            raise RuntimeError("O Chrome eproc não está aberto. Clique em Abrir Chrome eproc.") from erro

        # Uma segunda conexão Playwright também pode fechar o aviso automaticamente.
        for contexto in navegador.contexts:
            contexto.on("dialog", preservar_aviso)
        yield navegador


def ler_processo(host=E_PROC_HOST, aba=None):
    with conectar_chrome(host) as navegador:
        try:
            paginas = [pagina for contexto in navegador.contexts for pagina in contexto.pages]
            if aba is None:
                pagina = selecionar_aba(paginas, host)
            else:
                pagina = next(
                    (pagina for pagina in paginas
                     if identificar_aba(pagina) == aba),
                    None,
                )
                if pagina is None:
                    raise RuntimeError("A aba selecionada foi fechada. Atualize as abas.")
                url_pdf = url_do_pdf(pagina)
                if url_pdf:
                    return ler_pdf(pagina, url_pdf)
                if eh_decisao(pagina, host):
                    return ler_decisao(pagina)
                if eh_sgd(pagina, host):
                    return "", ler_sgd(pagina), "", None
                if next(paginas_de_processo([pagina], host), None) is None:
                    raise RuntimeError(ABA_SEM_PROCESSO)
            revelar_chave(pagina)
            dados_dom = dados_do_processo(pagina)
            texto_pagina = pagina.locator("body").inner_text(timeout=5000)
            decisoes = pagina.get_by_text(re.compile(r"^\s*DECDESP\w*\s*$", re.I))
            numeros = decisoes.evaluate_all(
                "links => links.map(link => link.closest('tr')?.cells[0]?.innerText ?? '')"
            )
            if not numeros:
                raise RuntimeError("Nenhuma decisão DECDESP foi encontrada na aba do processo.")

            eventos = [re.match(r"\s*(\d{1,8})\b", numero) for numero in numeros]
            indice = max(
                range(len(eventos)),
                key=lambda i: (int(eventos[i][1]) if eventos[i] else -1, i),
            )
            evento = eventos[indice][1] if eventos[indice] else None

            abertas = set(pagina.context.pages)
            ja_aberta = next(
                (outra for outra in abertas
                 if eh_decisao(outra, host) and evento
                 and re.match(rf"\s*Evento {evento}\b", outra.title() or "")),
                None,
            )
            if ja_aberta is not None:
                return texto_pagina, dados_dom, texto_da_aba(ja_aberta), evento
            with pagina.expect_popup(timeout=12000) as popup:
                decisoes.nth(indice).click(timeout=5000)
            decisao = popup.value
            try:
                decisao.wait_for_load_state("domcontentloaded", timeout=12000)
                texto_decisao = decisao.locator("body").inner_text(timeout=5000)
            finally:
                # O eproc pode reaproveitar a aba da decisão que o usuário já deixou aberta.
                if decisao not in abertas:
                    decisao.close()
            return texto_pagina, dados_dom, texto_decisao, evento
        except Error:
            raise RuntimeError("Não foi possível ler o processo ou abrir a decisão no eproc.") from None
