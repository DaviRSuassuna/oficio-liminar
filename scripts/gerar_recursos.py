"""Gera o ícone, o guia, o modelo de exemplo e as decisões fictícias."""

from pathlib import Path
from struct import pack
import sys
from textwrap import wrap
from urllib.parse import quote

from docx import Document
from lxml import html
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


RAIZ = Path(__file__).resolve().parents[1]
RECURSOS = RAIZ / "repetitivo" / "recursos"

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(RAIZ))

from repetitivo.oficio import MARCADORES_NOMEADOS


EXEMPLOS = {
    "juizo": "Vara de Exemplo",
    "comarca": "Cidade Fictícia",
    "autos": "0000000-00.2026.8.27.0000",
    "chave": "000000000000",
    "autor": "Pessoa de Exemplo",
    "documento": "000.000.000-00",
    "tipo_documento": "CPF",
    "dispositivo": "Determine-se a providência descrita no exemplo.",
    "evento": "10",
    "uc": "0000000",
    "numero_oficio": "015",
    "sgd": "2026/09069/000015",
    "data": "27 de novembro de 2026",
    "ano": "2026",
}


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


def gerar_icones(navegador):
    tamanhos = (16, 32, 48, 256)
    imagens = [imagem_png(navegador, tamanho) for tamanho in tamanhos]
    indice = bytearray(pack("<HHH", 0, 1, len(tamanhos)))
    offset = len(indice) + 16 * len(tamanhos)
    for tamanho, imagem in zip(tamanhos, imagens):
        largura = tamanho % 256
        indice.extend(pack("<BBBBHHII", largura, largura, 0, 0, 1, 32, len(imagem), offset))
        offset += len(imagem)
    (RECURSOS / "icone.ico").write_bytes(indice + b"".join(imagens))
    (RECURSOS / "icone.png").write_bytes(imagens[-1])


def gerar_guia(navegador):
    linhas = "\n".join(
        f"<tr><td><code>{marcador}</code></td><td>{EXEMPLOS[campo]}</td></tr>"
        for marcador, campo in MARCADORES_NOMEADOS.items()
    )
    pagina = navegador.new_page()
    pagina.set_content(f"""<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><title>Como montar um modelo</title>
<style>
@page {{ size: A4; margin: 17mm 20mm; }}
* {{ box-sizing: border-box; }}
body {{ font: 11pt/1.4 "Segoe UI", Arial, sans-serif; color: #172b45; margin: 0; }}
h1 {{ font-size: 24pt; margin: 0 0 6pt; }}
h2 {{ font-size: 13pt; margin: 14pt 0 4pt; }}
p {{ margin: 0 0 6pt; }}
ol {{ padding-left: 18pt; margin: 0; }}
li {{ padding-bottom: 3pt; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ text-align: left; padding: 4pt 8pt; border-bottom: 1px solid #d5dfe9; }}
th {{ background: #e9f0f8; }}
code {{ font: 10pt Consolas, monospace; color: #163f6c; }}
</style>
<h1>Como montar um modelo</h1>
<p>Um marcador indica onde o programa deve colocar um valor. Por exemplo, onde você digitar
<code>{{{{AUTOR}}}}</code>, o programa colocará o nome da parte autora.</p>
<h2>No Word e no programa</h2>
<ol>
  <li>Digite cada marcador no lugar em que o valor deve aparecer. Copie o nome e as chaves exatamente como na tabela. Você pode repetir marcadores e usar só os que precisa.</li>
  <li>Formate o marcador como você quer que o valor apareça, por exemplo, em negrito. Salve o arquivo em formato Word (.docx).</li>
  <li>Na primeira tela do programa, clique em <strong>Adicionar modelo</strong> e escolha o arquivo salvo.</li>
</ol>
<h2>Marcadores disponíveis</h2>
<table><thead><tr><th>Marcador</th><th>Exemplo de valor fictício</th></tr></thead>
<tbody>{linhas}</tbody></table>
<h2>Campos vazios e modelos antigos</h2>
<p>Se faltar um valor, o ofício sai com <strong>PREENCHER</strong> naquele lugar.
O modelo antigo com nove <strong>PREENCHER</strong> continua valendo. Use apenas um formato de marcador por modelo.</p>
<p>O programa preenche os campos da tabela. Para acrescentar um campo novo, é preciso alterar o programa.</p>
</html>""")
    pagina.pdf(path=RECURSOS / "guia-modelos.pdf", prefer_css_page_size=True, print_background=True)
    pagina.close()


def gerar_modelo_exemplo():
    documento = Document()
    documento.add_heading("ÓRGÃO EXEMPLO", 0)
    documento.add_paragraph("OFÍCIO Nº {{NUMERO_OFICIO}}/{{ANO}}")
    documento.add_paragraph("SGD Nº {{SGD}}")
    documento.add_paragraph("Cidade Fictícia, {{DATA}}.")
    documento.add_paragraph("Ao Setor de Atendimento do Órgão Destinatário")
    documento.add_paragraph("Assunto: encaminhamento de decisão")
    documento.add_paragraph("Juízo: {{JUIZO}} | Comarca: {{COMARCA}}")
    documento.add_paragraph("Autos: {{AUTOS}} | Chave: {{CHAVE}}")
    documento.add_paragraph("Autor: {{AUTOR}} | {{TIPO_DOCUMENTO}}: {{DOCUMENTO}}")
    documento.add_paragraph("Solicitamos a análise da decisão do evento {{EVENTO}}, referente à unidade {{UC}}.")
    documento.add_paragraph("Dispositivo:")
    documento.add_paragraph("{{DISPOSITIVO}}")
    documento.add_paragraph("Atenciosamente,")
    documento.add_paragraph("Equipe do Órgão Exemplo")
    documento.save(RECURSOS / "modelo-exemplo.docx")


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
    from playwright.sync_api import sync_playwright

    RECURSOS.mkdir(exist_ok=True)
    gerar_modelo_exemplo()
    gerar_decisoes()
    with sync_playwright() as playwright:
        navegador = playwright.chromium.launch(channel="chrome", headless=True)
        gerar_guia(navegador)
        gerar_icones(navegador)
        navegador.close()
