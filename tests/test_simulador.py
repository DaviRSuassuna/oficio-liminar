import pytest
from docx import Document

from repetitivo.eproc import ler_processo, listar_abas
from repetitivo.extracao import extrair_campos
from repetitivo.oficio import CAMPOS, MARCADOR, caminho_oficio, preencher
from repetitivo.simulador import HOST, abrir_chrome, localizar_chrome, servidor


def test_simulador_gera_oficio(tmp_path):
    chrome = localizar_chrome()
    if chrome is None:
        pytest.skip("Chrome não encontrado nos caminhos padrão do Windows")

    with servidor() as url, abrir_chrome(chrome, url, headless=True, pasta_temporaria=tmp_path):
        abas = listar_abas(HOST)
        assert len(abas) == 2
        assert len({aba.id for aba in abas}) == 2
        assert {aba.numero for aba in abas} == {
            "0000456-00.2026.8.27.0000", "0000789-00.2026.8.27.0000"
        }
        assert all(aba.titulo == "Processo fictício" for aba in abas)
        assert listar_abas(HOST) == abas

        por_numero = {aba.numero: aba.id for aba in abas}
        campos = extrair_campos(
            *ler_processo(host=HOST, aba=por_numero["0000456-00.2026.8.27.0000"])
        )
        segundo = extrair_campos(
            *ler_processo(host=HOST, aba=por_numero["0000789-00.2026.8.27.0000"])
        )
        assert segundo["autos"] == "0000789-00.2026.8.27.0000"
        assert segundo["autor"] == "CAIO EXEMPLO FICTÍCIO"
        assert segundo["uc"] == "000.000.020-00"
        assert segundo["evento"] == "10"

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
