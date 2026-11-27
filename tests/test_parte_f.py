import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.request import urlopen

import pytest

from repetitivo.app import Aplicativo, campos_para_preencher, proximo_numero
from repetitivo.eproc import extrair_texto_pdf, ler_pdf, url_do_pdf
from repetitivo.extracao import classificar_texto_pdf, extrair_campos
from repetitivo.simulador import PAGINAS, PRIMEIRO_PROCESSO, servidor


def test_extrair_pdf_simulado():
    texto, titulo = extrair_texto_pdf((PAGINAS / f"decisao-10-{PRIMEIRO_PROCESSO}.pdf").read_bytes())
    campos = extrair_campos(*classificar_texto_pdf(texto, titulo))
    assert campos["autos"] == "0000456-00.2026.8.27.0000"
    assert campos["autor"] == "MARINA CENÁRIO FICTÍCIO"
    assert campos["juizo"] == "Juízo da 2ª Vara da Fazenda Pública"
    assert campos["comarca"] == "Comarca de Vila Inventada"
    assert campos["evento"] == "10"
    assert campos["uc"] == "000.000.010-00"
    assert campos["dispositivo"].startswith("Ante o exposto")
    assert campos["dispositivo"].endswith("Intimem-se. Cumpra-se.")
    assert campos["chave"] is None
    assert campos["documento"] is None


def test_rota_pdf_simulada():
    with servidor() as url:
        url_pdf = url.replace("processo_selecionar", "acessar_pdf") + "&evento=10"
        with urlopen(url_pdf, timeout=3) as resposta:
            assert resposta.headers.get_content_type() == "application/pdf"
            texto, _ = extrair_texto_pdf(resposta.read())
    assert "III - DISPOSITIVO" in texto


def test_pdf_invalido():
    with pytest.raises(RuntimeError, match="extrair o texto"):
        extrair_texto_pdf(b"Arquivo invalido")


@pytest.mark.parametrize("url, mime_pdf, esperado", [
    ("https://example.test/decisao.PDF?evento=10", False, True),
    ("https://example.test/documento", True, True),
    ("https://example.test/processo", False, False),
])
def test_identificar_pdf(url, mime_pdf, esperado):
    pagina = SimpleNamespace(url=url, evaluate=Mock(return_value=mime_pdf))
    assert url_do_pdf(pagina) == (url if esperado else None)


def test_pdf_no_visualizador_do_chrome():
    pagina = SimpleNamespace(
        url="chrome-extension://mhjfbmdgcfjbbpaeojofohoefgiehjai/index.html"
        "?src=https%3A%2F%2Fexample.test%2Fdocumento",
    )
    assert url_do_pdf(pagina) == "https://example.test/documento"


def test_ler_pdf_pela_sessao_da_aba():
    url = "https://example.test/documento"
    resposta = Mock(ok=True)
    resposta.body.return_value = (PAGINAS / f"decisao-10-{PRIMEIRO_PROCESSO}.pdf").read_bytes()
    request = Mock()
    request.get.return_value = resposta
    pagina = SimpleNamespace(context=SimpleNamespace(request=request), title=lambda: "Evento 23 - Decisão")
    campos = extrair_campos(*ler_pdf(pagina, url))
    request.get.assert_called_once_with(url, timeout=12000)
    resposta.dispose.assert_called_once_with()
    assert campos["evento"] == "23"


def test_pdf_de_processo_e_preenchimento_incremental():
    texto = """Nº do processo: 0000001-00.2026.8.27.0001
Órgão Julgador
Juízo da 1ª Vara de Fazenda Pública de Cidade Exemplo
Chave do processo: AB123456
AUTOR
MARINA FICTÍCIA (000.111.222-00) - Pessoa Física
RÉU
"""
    resultado = extrair_campos(*classificar_texto_pdf(texto, "Processo fictício"))
    atuais = dict.fromkeys(resultado, "")
    atuais.update(autor="Autora conferida", chave=" PREENCHER ", dispositivo="Texto já revisado")
    atualizacoes = campos_para_preencher(atuais, resultado)
    assert atualizacoes == {
        "juizo": "Juízo da 1ª Vara de Fazenda Pública",
        "comarca": "Comarca de Cidade Exemplo",
        "autos": "0000001-00.2026.8.27.0001",
        "chave": "AB123456",
        "documento": "000.111.222-00",
    }


@pytest.mark.parametrize("ultimo, esperado", [("0009", "0010"), ("099", "100"), ("999", "1000"), ("", "")])
def test_proxima_numeracao(ultimo, esperado):
    assert proximo_numero(ultimo) == esperado


def test_ultimos_numeros_no_config(tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"modelo": "modelo.docx", "pasta": "saida"}), encoding="utf-8")
    app = SimpleNamespace(
        config=config, modelo=Mock(), pasta=Mock(), numero_oficio=Mock(), sgd=Mock(),
        data=Mock(), ultimos_numeros={"numero_oficio": "", "sgd": ""},
    )
    Aplicativo.carregar_config(app)
    app.modelo.set.assert_called_once_with("modelo.docx")
    app.pasta.set.assert_called_once_with("saida")
    app.modelo.get.return_value = "modelo.docx"
    app.pasta.get.return_value = "saida"
    app.ultimos_numeros.update(numero_oficio="0009", sgd="0015")
    Aplicativo.salvar_config(app)

    app.ultimos_numeros = {"numero_oficio": "", "sgd": ""}
    Aplicativo.carregar_config(app)
    Aplicativo.sugerir_dados_oficio(app)
    app.numero_oficio.set.assert_called_once_with("0010")
    app.sgd.set.assert_called_once_with("0016")
    app.data.set.assert_called_once_with(date.today().strftime("%d/%m/%Y"))
