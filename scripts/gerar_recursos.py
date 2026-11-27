"""Gera o ícone do aplicativo e as decisões fictícias em PDF."""

from pathlib import Path
from struct import pack
from textwrap import wrap
from urllib.parse import quote

from lxml import html
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


RAIZ = Path(__file__).resolve().parents[1]


ICONE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect x="2" y="2" width="60" height="60" rx="14" fill="#1f3a5f"/>
<path d="M19 12h19l11 11v29a3 3 0 0 1-3 3H19a3 3 0 0 1-3-3V15a3 3 0 0 1 3-3z" fill="#f4f7fb"/>
<path d="M38 12v8a3 3 0 0 0 3 3h8z" fill="#c9d6e6"/>
<rect x="22" y="29" width="20" height="3" rx="1.5" fill="#9fb3cc"/>
<rect x="22" y="36" width="20" height="3" rx="1.5" fill="#9fb3cc"/>
<rect x="22" y="43" width="12" height="3" rx="1.5" fill="#9fb3cc"/>
<circle cx="44" cy="46" r="9" fill="#2f80c4"/>
<path d="M40 46.5l3 3 5.5-6" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""


def imagem_png(navegador, tamanho):
    pagina = navegador.new_page(viewport={"width": tamanho, "height": tamanho})
    pagina.set_content(
        f'<body style="margin:0;background:transparent">'
        f'<img src="data:image/svg+xml;utf8,{quote(ICONE_SVG)}" width="{tamanho}" height="{tamanho}">'
    )
    imagem = pagina.screenshot(omit_background=True)
    pagina.close()
    return imagem


def gerar_icones():
    from playwright.sync_api import sync_playwright

    pasta = RAIZ / "repetitivo" / "recursos"
    pasta.mkdir(exist_ok=True)
    tamanhos = (16, 32, 48, 256)
    with sync_playwright() as playwright:
        navegador = playwright.chromium.launch(channel="chrome", headless=True)
        imagens = [imagem_png(navegador, tamanho) for tamanho in tamanhos]
        navegador.close()
    indice = bytearray(pack("<HHH", 0, 1, len(tamanhos)))
    offset = len(indice) + 16 * len(tamanhos)
    for tamanho, imagem in zip(tamanhos, imagens):
        largura = tamanho % 256
        indice.extend(pack("<BBBBHHII", largura, largura, 0, 0, 1, 32, len(imagem), offset))
        offset += len(imagem)
    (pasta / "icone.ico").write_bytes(indice + b"".join(imagens))
    (pasta / "icone.png").write_bytes(imagens[-1])


def linha_pdf(texto):
    literal = texto.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return f"({literal}) Tj T*"


def gerar_decisoes():
    from repetitivo.simulador import PAGINAS, PROCESSOS, TITULO_DECISAO_PDF

    modelo = (PAGINAS / "decisao-10.html").read_text(encoding="utf-8")
    for numero, (autos, autor, uc) in PROCESSOS.items():
        documento = html.fromstring(
            modelo.replace("{{autos}}", autos).replace("{{autor}}", autor).replace("{{uc}}", uc)
        )
        paragrafos = [
            " ".join(elemento.text_content().split())
            for elemento in documento.xpath("//main//*[self::p or self::h1 or self::h2 or self::address]")
        ]
        pdf = PdfWriter()
        pdf.add_metadata({"/Title": TITULO_DECISAO_PDF})
        fonte = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Times-Roman"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        })
        comandos = []
        for paragrafo in paragrafos:
            linhas = [linha_pdf(linha) for linha in wrap(paragrafo, 90)]
            if len(comandos) + len(linhas) > 49:
                adicionar_pagina(pdf, fonte, comandos)
                comandos = []
            comandos.extend([*linhas, "T*"])
        adicionar_pagina(pdf, fonte, comandos)
        pdf.write(PAGINAS / f"decisao-10-{numero}.pdf")


def adicionar_pagina(pdf, fonte, comandos):
    pagina = pdf.add_blank_page(width=595, height=842)
    pagina[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): fonte})
    })
    conteudo = DecodedStreamObject()
    conteudo.set_data(("\n".join(["BT /F1 11 Tf 14 TL 50 790 Td", *comandos, "ET"])).encode("cp1252"))
    pagina.replace_contents(conteudo)


if __name__ == "__main__":
    gerar_icones()
    gerar_decisoes()
