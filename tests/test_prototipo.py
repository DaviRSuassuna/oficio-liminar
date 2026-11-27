from pathlib import Path
import re

import pytest
from docx import Document

from repetitivo.extracao import extrair_campos, identificar_dispositivo, tipo_documento
from repetitivo.oficio import CAMPOS, caminho_oficio, preencher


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
        "juizo": "Juízo da 1ª Vara de Fazenda Pública",
        "comarca": "Comarca de Cidade Exemplo",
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
                               "00.111.222/0000-00", "g\nh", "i", None)))
    destino = caminho_oficio(tmp_path, campos["autos"])
    assert destino.name == "Oficio - 0000001-00.2026.8.27.0001.docx"
    preencher(modelo, campos, destino)
    assert texto_oficio(destino) == (
        "a \nb \n0000001-00.2026.8.27.0001 \nd \ne \nCNPJ nº 00.111.222/0000-00 \ng\nh \ni \nPREENCHER "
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


@pytest.mark.skipif(not REAIS.is_dir(), reason="Arquivos reais indisponíveis")
def test_arquivos_reais():
    from tempfile import TemporaryDirectory

    pagina = ler(REAIS, "pagina-processo.txt")
    decisao = ler(REAIS, "decisao-evento10.txt")
    campos = extrair_campos(pagina, {}, decisao, None)
    assert campos["dispositivo"] and campos["dispositivo"].startswith("Ante o exposto")
    assert "Gurupi-TO, data certificada" not in campos["dispositivo"]
    assert campos["dispositivo"].endswith("Intimem-se. Cumpra-se.")
    autos = re.search(r"Nº do processo[^\n]*\n\s*(\S+)", pagina)
    uc = re.search(r"unidade consumidora nº\s+(\S+)", decisao, re.I)
    assert autos and campos["autos"] == autos[1]
    assert uc and campos["uc"] == uc[1].rstrip(",.")
    with TemporaryDirectory(dir=REAIS) as pasta:
        destino = caminho_oficio(pasta, campos["autos"])
        preencher(REAIS / "LIMN - SEF - SUSP SCEE.docx", campos, destino)
        assert texto_oficio(destino).count("PREENCHER") == 2
