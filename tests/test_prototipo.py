from pathlib import Path

import pytest
from docx import Document

from repetitivo.extracao import extrair_campos, identificar_dispositivo, tipo_documento
from repetitivo.oficio import CAMPOS, caminho_nomeado, caminho_oficio, preencher, validar_data


FIXTURES = Path(__file__).parent / "fixtures"
REAIS = Path(__file__).resolve().parents[1] / "dados-reais"


def ler(pasta, nome):
    return (pasta / nome).read_text(encoding="utf-8-sig")


def texto_oficio(caminho):
    return "\n".join(paragrafo.text for paragrafo in Document(caminho).paragraphs)


def test_extracao():
    campos = extrair_campos(
        ler(FIXTURES, "processo.txt"), {}, ler(FIXTURES, "decisao.txt"), "99"
    )
    assert campos == {
        "juizo": "Juízo da 1ª Vara de Fazenda Pública de Cidade Exemplo",
        "classe": "Procedimento Comum Cível",
        "autos": "0000001-00.2026.8.27.0001",
        "chave": "AB123456",
        "autor": "NOME FICTÍCIO",
        "documento": "000.111.222-00",
        "dispositivo": (
            "Ante o exposto, defiro a medida para a unidade consumidora nº 123.456.789-00."
            "\n\nA medida também abrange a unidade consumidora nº 987.654.321-00."
            "\nA primeira unidade consumidora nº 123.456.789-00 permanece abrangida."
        ),
        "evento": "99",
        "uc": "123.456.789-00, 987.654.321-00",
    }
    assert tipo_documento(campos["documento"]) == "CPF"


def test_ausencias_e_coluna_reu():
    texto = "AUTOR\nRÉU\nRÉU FICTÍCIO (000.555.666-00) - Pessoa Física"
    assert extrair_campos(texto, {}, "", None) == dict.fromkeys(CAMPOS)


@pytest.mark.parametrize("titulo", ["DISPOSITIVO:\n", ""])
def test_dispositivo_ate_assinatura(titulo):
    assert identificar_dispositivo(
        titulo + "Ante o exposto, defiro.\nDocumento eletrônico assinado digitalmente."
    ) == "Ante o exposto, defiro."


def test_preencher_e_confirmar_sobrescrita(tmp_path):
    modelo = tmp_path / "modelo.docx"
    documento = Document()
    documento.sections[0].header.paragraphs[0].text = "Cabeçalho manual"
    for campo in CAMPOS:
        paragrafo = documento.add_paragraph()
        if campo == "documento":
            paragrafo.add_run("CPF nº ")
        paragrafo.add_run("PREENCHER ").bold = True
    documento.save(modelo)

    campos = dict(zip(CAMPOS, ("a", "b", "0000001-00.2026.8.27.0001", "d", "e",
                               "00.111.222/0000-00", "g.\nH", "i", None)))
    destino = caminho_oficio(tmp_path, campos["autos"])
    assert destino.name == "Oficio - 0000001-00.2026.8.27.0001.docx"
    preencher(modelo, campos, destino)
    assert texto_oficio(destino) == (
        "a \nb \n0000001-00.2026.8.27.0001 \nd \ne \nCNPJ nº 00.111.222/0000-00 \ng.\nH \ni \nPREENCHER "
    )
    saida = Document(destino)
    assert saida.sections[0].header.paragraphs[0].text == "Cabeçalho manual"
    assert all(paragrafo.runs[-1].bold for paragrafo in saida.paragraphs)

    campos["autor"] = "Novo nome fictício"
    with pytest.raises(FileExistsError):
        preencher(modelo, campos, destino)
    assert "Novo nome fictício" not in texto_oficio(destino)
    preencher(modelo, campos, destino, sobrescrever=True)
    assert "Novo nome fictício" in texto_oficio(destino)


def test_modelo_invalido(tmp_path):
    modelo = tmp_path / "modelo.docx"
    documento = Document()
    documento.add_paragraph("PREENCHER")
    documento.save(modelo)
    with pytest.raises(ValueError, match="exatamente 9"):
        preencher(modelo, {}, tmp_path / "oficio.docx")


def test_cabecalho_dispositivo_e_pontuacao(tmp_path):
    modelo = tmp_path / "modelo.docx"
    documento = Document()
    documento.add_paragraph("Texto introdutório")
    for partes in (
        ("OFÍCIO Nº ", "xx", "/", "202", "6", "-GAB/PGE "),
        ("SGD Nº 202", "6", "/09069/", "xx", "\t"),
        ("  Palmas, ", "", "10 de novembro de 2026", "."),
    ):
        paragrafo = documento.add_paragraph()
        for indice, parte in enumerate(partes):
            paragrafo.add_run(parte).bold = indice % 2 == 0
    documento.paragraphs[-1].alignment = 2

    for campo in CAMPOS:
        paragrafo = documento.add_paragraph()
        if campo == "dispositivo":
            paragrafo.alignment = 3
            paragrafo.paragraph_format.left_indent = 180
            paragrafo.paragraph_format.space_after = 240
        marcador = paragrafo.add_run("PREENCHER ." if campo == "autor" else "PREENCHER")
        marcador.font.name = "Arial"
        marcador.bold = True
        if campo == "dispositivo":
            paragrafo.add_run(" ")
            paragrafo.add_run(".")
        if campo == "evento":
            paragrafo.add_run(" .")
    documento.save(modelo)

    destino = tmp_path / "oficio.docx"
    preencher(
        modelo,
        {"dispositivo": "Defiro o pedido\nnos termos acima.\n\nintimem-se.\nCumpra-se.",
         "autor": "Nome fictício.", "evento": "10"},
        destino,
        numero_oficio="123",
        sgd="4567",
        data="29/02/2028",
    )
    saida = Document(destino)
    assert [p.text for p in saida.paragraphs[1:4]] == [
        "OFÍCIO Nº 123/2028-GAB/PGE ",
        "SGD Nº 2028/09069/4567\t",
        "  Palmas, 29 de fevereiro de 2028.",
    ]
    for original, atualizado in zip(documento.paragraphs[1:4], saida.paragraphs[1:4]):
        assert [r.bold for r in atualizado.runs] == [r.bold for r in original.runs]
        assert atualizado.alignment == original.alignment

    assert saida.paragraphs[8].text == "Nome fictício."
    dispositivo = saida.paragraphs[10:13]
    assert [p.text for p in dispositivo] == [
        "Defiro o pedido nos termos acima.", "intimem-se.", "Cumpra-se."
    ]
    for paragrafo in dispositivo:
        assert paragrafo.alignment == 3
        assert paragrafo.paragraph_format.left_indent == documento.paragraphs[10].paragraph_format.left_indent
        assert paragrafo.paragraph_format.space_after == documento.paragraphs[10].paragraph_format.space_after
        assert paragrafo.runs[0].font.name == "Arial"
        assert paragrafo.runs[0].bold
    assert saida.paragraphs[13].text == "10 ."

    destino_vazio = tmp_path / "sem-dados.docx"
    preencher(modelo, {}, destino_vazio)
    assert [p.text for p in Document(destino_vazio).paragraphs[:4]] == [
        p.text for p in documento.paragraphs[:4]
    ]


@pytest.mark.parametrize("data", ["1/01/2028", "29/02/2027", "01/13/2028"])
def test_data_invalida(data):
    with pytest.raises(ValueError, match="dd/mm/aaaa"):
        validar_data(data)


def test_nome_editado(tmp_path):
    assert caminho_nomeado(tmp_path, 'Ofício: "Teste"?.DOCX') == tmp_path / "Ofício Teste.docx"
    with pytest.raises(ValueError, match="válido"):
        caminho_nomeado(tmp_path, "con.docx")


MODELO_REAL = REAIS / "LIMN - SEF - SUSP SCEE.docx"


@pytest.mark.skipif(not MODELO_REAL.is_file(), reason="Modelo real indisponível")
def test_modelo_real_com_dados_inventados(tmp_path):
    campos = dict.fromkeys(CAMPOS, "Dado fictício")
    campos["dispositivo"] = "Defiro o pedido\nnos termos acima.\nIntimem-se."
    campos["uc"] = "123.456.789-00."
    destino = tmp_path / "oficio.docx"
    preencher(MODELO_REAL, campos, destino, numero_oficio="321", sgd="987", data="01/03/2028")
    texto = "\n".join(
        paragrafo.text
        for paragrafo in Document(destino).element.body.xpath(".//w:p")
    )
    assert "OFÍCIO Nº 321/2028-GAB/PGE" in texto
    assert "SGD Nº 2028/09069/987" in texto
    assert "Palmas, 1 de março de 2028." in texto
    assert "Defiro o pedido nos termos acima.\nIntimem-se." in texto
    assert "Intimem-se. ." not in texto
    assert "123.456.789-00.." not in texto
    assert "PREENCHER" not in texto


def test_juizo_sem_rotulo_e_classe_da_pagina():
    # No eproc, [id*="OrgaoJulgador"] pode devolver o rótulo em vez do valor.
    texto = (
        "Nº do processo:\tClasse da ação:\tCompetência:\n"
        "0000001-00.2026.8.27.0001\tMANDADO DE SEGURANÇA CÍVEL\tCÍVEL\n"
        "Órgão Julgador:\tJuiz(a):\n"
        "Juizo da 1ª Vara de Fazenda Pública de Cidade Exemplo\tJUÍZA FICTÍCIA\n"
    )
    campos = extrair_campos(texto, {"orgao": "Órgão Julgador:", "classe": "Classe da ação:"}, "", None)
    assert campos["juizo"] == "Juízo da 1ª Vara de Fazenda Pública de Cidade Exemplo"
    assert campos["classe"] == "Mandado de Segurança Cível"


def test_decisao_html_traz_classe_juizo_e_ordinal_sem_simbolo():
    from repetitivo.extracao import classificar_texto_pdf

    texto = (
        "Poder Judiciário\nTribunal de Justiça do Estado do Tocantins\n"
        "1a Vara da Fazenda e Registros Públicos de Cidade Exemplo\n"
        "PROCEDIMENTO COMUM CÍVEL N° 0000001-00.2026.8.27.0001/TO\n"
        "AUTOR: NOME FICTÍCIO\nRÉU: ESTADO DO TOCANTINS\nDESPACHO/DECISÃO\n"
        "III - DISPOSITIVO\nAnte o exposto, defiro.\n"
    )
    campos = extrair_campos(*classificar_texto_pdf(texto, "Evento 10 - DECDESPA1"))
    assert campos["juizo"] == "Juízo da 1a Vara da Fazenda e Registros Públicos de Cidade Exemplo"
    assert campos["classe"] == "Procedimento Comum Cível"
    assert campos["evento"] == "10"


def test_cadastro_sgd_traz_apenas_sugestao_de_numero_do_oficio():
    from repetitivo.extracao import extrair_sgd

    campos = [
        {"rotulo": "DATA DE ABERTURA:*", "valor": "28/11/2026"},
        {"rotulo": "REFERÊNCIA:", "valor": "2026/09069/000045"},
        {"rotulo": "IDENTIFICAÇÃO:*", "valor": "00123/2026/GAB - GERAL"},
    ]
    assert extrair_sgd(campos) == {"numero_oficio": "00123"}
    assert extrair_sgd([]) == {}


def test_ler_aviso_sgd():
    from repetitivo.extracao import ler_aviso_sgd

    aviso = (
        "O DOCUMENTO 2026/09069/078484 FOI INCLUÍDO COM SUCESSO. "
        "NÚMERO DE IDENTIFICAÇÃO AUTOMÁTICA: 4556/2026/SFT "
        "A CARGA DO MESMO ENCONTRA-SE NA UNIDADE SFT."
    )
    esperado = {
        "numero_oficio": "4556",
        "sgd": "078484",
        "conferir": ["Unidade da identificação no aviso é SFT. O modelo usa GAB."],
    }
    assert ler_aviso_sgd(aviso, 2026) == esperado
    assert ler_aviso_sgd("\n " + aviso.replace(" ", " \n\t").replace("/", " / "), "2026") == esperado
    divergente = aviso.replace("2026/09069", "2025/01234").replace("4556/2026", "4556/2024")
    assert ler_aviso_sgd(divergente, 2026) == {
        **esperado,
        "conferir": [
            "Ano do campo SGD no aviso é 2025. A data do ofício indica 2026.",
            "Ano do campo identificação automática no aviso é 2024. A data do ofício indica 2026.",
            "Órgão do SGD no aviso é 01234. O modelo usa 09069.",
            *esperado["conferir"],
        ],
    }
    assert ler_aviso_sgd("2026/09069/000045 · 00123/2026/GAB") == {}


def test_abas_de_processos_diferentes_sao_recusadas():
    from repetitivo.app import juntar_leituras

    processo = {"autos": "0000001-00.2026.8.27.0001", "autor": "NOME FICTÍCIO", "uc": None}
    decisao = {"autos": "0000001-00.2026.8.27.0001", "uc": "000.000.010-00", "autor": "OUTRO"}
    sgd = {"numero_oficio": "00123", "sgd": "000045"}
    assert juntar_leituras([processo, decisao, sgd]) == {
        "autos": "0000001-00.2026.8.27.0001", "autor": "NOME FICTÍCIO", "uc": "000.000.010-00",
        "numero_oficio": "00123", "sgd": "000045",
    }
    with pytest.raises(ValueError, match="processos diferentes"):
        juntar_leituras([processo, {"autos": "0000002-00.2026.8.27.0001"}])


def test_ler_numeros_sgd_em_qualquer_tela():
    from repetitivo.extracao import ler_numeros_sgd

    tela = "Documento: 2026/09069/000045\nIdentificação: 00123/2026/GAB\nAssunto: liminar"
    assert ler_numeros_sgd(tela, 2026) == {"conferir": [], "sgd": "000045", "numero_oficio": "00123"}
    assert ler_numeros_sgd("Nada aqui") == {}
    lista = "2026/09069/000045 00123/2026/GAB 2026/09069/000046 00124/2026/GAB"
    assert ler_numeros_sgd(lista) == {
        "conferir": ["A tela do SGD mostra mais de um número. Abra a tela do documento certo."]
    }
