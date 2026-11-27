import pytest
from docx import Document

from repetitivo.eproc import ler_processo
from repetitivo.extracao import extrair_campos
from repetitivo.oficio import CAMPOS, MARCADOR, caminho_oficio, preencher
from repetitivo.simulador import HOST, abrir_chrome, localizar_chrome, servidor


def test_simulador_gera_oficio(tmp_path):
    chrome = localizar_chrome()
    if chrome is None:
        pytest.skip("Chrome não encontrado nos caminhos padrão do Windows")

    with servidor() as url, abrir_chrome(chrome, url, headless=True, pasta_temporaria=tmp_path):
        campos = extrair_campos(*ler_processo(host=HOST))

    assert campos == {
        "juizo": "Juízo da 2ª Vara da Fazenda Pública",
        "comarca": "Comarca de Vila Inventada",
        "autos": "0000456-00.2026.8.27.0000",
        "chave": "TESTE202610",
        "autor": "MARINA CENÁRIO FICTÍCIO",
        "documento": "000.000.000-00",
        "dispositivo": (
            "Defiro a liminar para suspender a cobrança simulada "
            "na unidade consumidora nº 000.000.010-00."
        ),
        "evento": "10",
        "uc": "000.000.010-00",
    }

    modelo = tmp_path / "modelo.docx"
    documento = Document()
    for campo in CAMPOS:
        documento.add_paragraph(MARCADOR)
    documento.save(modelo)

    destino = caminho_oficio(tmp_path, campos["autos"])
    preencher(modelo, campos, destino)
    paragrafos = [paragrafo.text for paragrafo in Document(destino).paragraphs]
    assert MARCADOR not in "\n".join(paragrafos)
    assert paragrafos == list(campos.values())
