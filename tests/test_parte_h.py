import pytest
from docx import Document
from docx.oxml import OxmlElement
from pypdf import PdfReader

from repetitivo import oficio
from repetitivo.app import API, Configuracao, RECURSOS
from scripts.converter_modelo import converter
from test_parte_g import modelo_word


def test_marcadores_em_qualquer_ordem_repetidos_e_partidos(tmp_path):
    modelo, saida = (tmp_path / nome for nome in ("modelo.docx", "saida.docx"))
    documento = Document()
    paragrafo = documento.add_paragraph("{{UC}} | ")
    paragrafo.add_run("{{AU").bold = True
    paragrafo.add_run("TOR}} / {{AUTOR}}.").italic = True
    documento.save(modelo)
    oficio.preencher(modelo, {"autor": "Pessoa.", "uc": "012"}, saida)
    resultado = Document(saida).paragraphs[0]
    assert resultado.text == "012 | Pessoa. / Pessoa."
    assert resultado.runs[1].text == "Pessoa."
    assert resultado.runs[1].bold
    assert resultado.runs[2].italic


def test_previa_omite_texto_da_logo_e_oficio_mantem(tmp_path):
    modelo, saida = (tmp_path / nome for nome in ("modelo.docx", "saida.docx"))
    documento = Document()
    documento.add_paragraph("Autor: {{AUTOR}}")
    cabecalho = documento.sections[0].header
    cabecalho.paragraphs[0].text = "Texto do cabeçalho"
    for texto in ("Endereço da logo", "Endereço da logo", "{{UC}}"):
        caixa = cabecalho.add_paragraph().add_run()._r
        for tag in ("w:pict", "w:txbxContent", "w:p", "w:r", "w:t"):
            caixa.append(OxmlElement(tag))
            caixa = caixa[-1]
        caixa.text = texto
    documento.save(modelo)
    trechos = [trecho for paragrafo in oficio.previa(modelo) for trecho in paragrafo["trechos"]]
    assert [t.get("texto") or t["campo"] for t in trechos] == ["Texto do cabeçalho", "uc", "Autor: ", "autor"]
    oficio.preencher(modelo, {"autor": "Pessoa", "uc": "012"}, saida)
    xml = Document(saida).sections[0].header._element.xml
    assert xml.count("Endereço da logo") == 2 and "012" in xml


def test_valor_com_mesma_extensao_usa_formato_do_primeiro_run(tmp_path):
    modelo, saida = (tmp_path / nome for nome in ("modelo.docx", "saida.docx"))
    documento = Document()
    paragrafo = documento.add_paragraph()
    paragrafo.add_run("{{U").bold = True
    paragrafo.add_run("C}}").italic = True
    documento.save(modelo)
    oficio.preencher(modelo, {"uc": "123456"}, saida)
    assert [run.text for run in Document(saida).paragraphs[0].runs] == ["123456", ""]


def test_dispositivo_repetido_e_partido_em_paragrafos(tmp_path):
    modelo, saida = (tmp_path / nome for nome in ("modelo.docx", "saida.docx"))
    documento = Document()
    paragrafo = documento.add_paragraph("{{AUTOR}}: {{DIS")
    paragrafo.add_run("POSITIVO}}. Depois: {{DISPOSITIVO}}. ({{EVENTO}})")
    documento.save(modelo)
    oficio.preencher(modelo, {"autor": "Pessoa", "dispositivo": "Primeiro.\n\nSegundo."}, saida)
    assert [p.text for p in Document(saida).paragraphs] == [
        "Pessoa: Primeiro.", "Segundo. Depois: Primeiro.", "Segundo. (PREENCHER)",
    ]


@pytest.mark.parametrize(("linha", "mensagem"), [
    ("{{AUTORR}}", r"desconhecido: \{\{AUTORR\}\}.*\{\{AUTOR\}\}"),
    ("{{AUTOR}} PREENCHER", "mistura"),
    ("Modelo sem marcador", "exatamente 9"),
])
def test_validacao(tmp_path, linha, mensagem):
    caminho = tmp_path / "modelo.docx"
    documento = Document()
    documento.add_paragraph(linha)
    documento.save(caminho)
    with pytest.raises(ValueError, match=mensagem):
        oficio.validar_modelo(caminho)


@pytest.mark.parametrize(("numero", "tipo", "data", "final_sgd", "cabecalho"), [
    ("000.000.000-00", "CPF", "27/11/2026", "001", "27 de novembro de 2026 | 2026 | 2026/09069/001"),
    ("00.000.000/0000-00", "CNPJ", "01/01/2027", "", "1 de janeiro de 2027 | 2027 | PREENCHER"),
    ("", "PREENCHER", "", "001", "PREENCHER | PREENCHER | PREENCHER"),
])
def test_tipo_documento_data_ano_e_sgd(tmp_path, numero, tipo, data, final_sgd, cabecalho):
    modelo, saida = (tmp_path / nome for nome in ("modelo.docx", "saida.docx"))
    documento = Document()
    documento.sections[0].header.paragraphs[0].text = "{{DATA}} | {{ANO}} | {{SGD}}"
    documento.add_paragraph("{{TIPO_DOCUMENTO}}")
    documento.save(modelo)
    oficio.preencher(modelo, {"documento": numero}, saida, sgd=final_sgd, data=data)
    resultado = Document(saida)
    assert resultado.paragraphs[0].text == tipo
    assert resultado.sections[0].header.paragraphs[0].text == cabecalho


@pytest.mark.parametrize(("linha", "usados"), [
    ("{{TIPO_DOCUMENTO}} {{SGD}} {{ANO}}", ["sgd", "data", "documento"]),
    ("{{AUTOR}} {{AUTOR}}", ["autor"]),
])
def test_previa_expoe_apenas_campos_usados_e_dependencias(tmp_path, linha, usados):
    caminho = tmp_path / "modelo.docx"
    documento = Document()
    documento.add_paragraph(linha)
    documento.save(caminho)
    config = Configuracao(None)
    config.incluir_modelo(str(caminho))
    previa = API(config).previa(str(caminho))
    assert previa["nomeados"]
    assert previa["campos"] == usados
    assert len(previa["paragrafos"]) == 1


def test_conversor_mantem_texto_quando_campos_estao_preenchidos(tmp_path):
    legado, nomeado, antes, depois = (
        tmp_path / nome for nome in ("legado.docx", "novo.docx", "antes.docx", "depois.docx")
    )
    modelo_word(legado)
    converter(legado, nomeado)
    oficio.validar_modelo(nomeado)
    campos = dict.fromkeys(oficio.CAMPOS, "Valor fictício") | {
        "documento": "00.000.000/0000-00", "dispositivo": "Primeiro.\n\nSegundo.",
    }
    for modelo, saida in ((legado, antes), (nomeado, depois)):
        oficio.preencher(modelo, campos, saida, "001", "002", "27/11/2026")
    assert [p.text for p in Document(antes).paragraphs] == [p.text for p in Document(depois).paragraphs]


def test_recursos_incluem_todos_os_marcadores():
    guia = PdfReader(RECURSOS / "guia-modelos.pdf")
    assert len(guia.pages) == 1
    pdf = guia.pages[0].extract_text()
    modelo = Document(RECURSOS / "modelo-exemplo.docx")
    marcadores = oficio.marcadores_nomeados(modelo)
    nomes = {marcador[0] for _, _, achados in marcadores for marcador in achados}
    assert nomes == oficio.MARCADORES_NOMEADOS.keys()
    assert all(marcador in pdf for marcador in nomes)


def test_manual_esta_disponivel_nas_configuracoes(tmp_path, monkeypatch):
    raiz = RECURSOS.parents[1]
    manual = RECURSOS / "manual-usuario.pdf"
    assert (raiz / "docs/manual-usuario.pdf").read_bytes() == manual.read_bytes()
    interface = raiz / "repetitivo/interface"
    html = (interface / "index.html").read_text(encoding="utf-8")
    assert 'id="manual-usuario"' in html.split('<dialog id="dialogo-config"')[1].split("</dialog>")[0]
    assert 'ligarAcao("manual-usuario", () => api().abrir_manual_usuario())' in (
        interface / "app.js"
    ).read_text(encoding="utf-8")

    abertos = []
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr("os.startfile", abertos.append)
    API(Configuracao(None)).abrir_manual_usuario()
    assert abertos == [tmp_path / "Repetitivo/manual-usuario.pdf"]
    assert abertos[0].read_bytes() == manual.read_bytes()
