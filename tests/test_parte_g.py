import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH

from repetitivo import atalho, eproc, oficio
from repetitivo.app import API, Configuracao, campo_vazio
from repetitivo.simulador import PAGINAS, PRIMEIRO_PROCESSO


def modelo_word(caminho, quantidade=9):
    documento = Document()
    documento.add_paragraph("OFÍCIO Nº xx/2026-GAB/PGE")
    documento.add_paragraph("SGD Nº 2026/09069/xx")
    documento.add_paragraph("Palmas, 10 de novembro de 2026.")
    for indice in range(quantidade):
        paragrafo = documento.add_paragraph()
        paragrafo.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        paragrafo.add_run("CPF " if indice == 5 else "Rótulo ")
        run = paragrafo.add_run("PREENCHER")
        run.bold = True
        run.italic = indice == 0
    documento.save(caminho)


def test_lista_migra_modelo_sem_duplicar_e_remove_sem_apagar(tmp_path):
    caminho = tmp_path / "Modelo fictício.docx"
    modelo_word(caminho)
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"modelo": str(caminho), "pasta": "saida"}), encoding="utf-8")
    configuracao = Configuracao(config)
    api = API(configuracao)
    assert [modelo["nome"] for modelo in api.iniciar()["modelos"]] == ["Modelo fictício"]
    assert configuracao.incluir_modelo(str(caminho)) is configuracao.modelos[0]
    guardado = configuracao.modelos[0]["caminho"]
    assert guardado == str(tmp_path / "modelos" / caminho.name)
    api.renomear_modelo(guardado, "Modelo revisado")
    relido = Configuracao(config)
    assert "modelo" not in relido.dados
    assert relido.dados["pasta"] == "saida"
    assert relido.modelos[0]["nome"] == "Modelo revisado"
    api = API(relido)
    api._janela = SimpleNamespace(create_confirmation_dialog=lambda *_args: False)
    assert not api.remover_modelo(guardado)
    assert len(Configuracao(config).modelos) == 1 and Path(guardado).exists()
    api._janela = SimpleNamespace(create_confirmation_dialog=lambda *_args: True)
    assert api.remover_modelo(guardado)
    assert Configuracao(config).modelos == []
    assert caminho.exists() and not Path(guardado).exists()


def test_modelo_adicionado_funciona_sem_o_original(tmp_path):
    original = tmp_path / "Modelo 2.docx"
    modelo_word(original)
    config = tmp_path / "dados" / "config.json"
    api = API(Configuracao(config))
    api._janela = SimpleNamespace(create_file_dialog=lambda *_args, **_kwargs: (str(original),))
    primeiro = api.adicionar_modelo()
    assert api.adicionar_modelo()["caminho"] == primeiro["caminho"]
    documento = Document(original)
    documento.add_paragraph("Texto novo")
    documento.save(original)
    segundo = api.adicionar_modelo()
    assert Path(segundo["caminho"]).name == "Modelo 2 (2).docx"
    original.unlink()

    relido = Configuracao(config)
    assert len(relido.modelos) == 2
    relido.dados["pasta"] = str(tmp_path)
    api = API(relido)
    assert api.previa(primeiro["caminho"])["paragrafos"]
    assert Path(api.gerar(primeiro["caminho"], {"autor": "Pessoa"}, "saida")["destino"]).exists()


def test_modelo_inacessivel_continua_na_lista_e_e_guardado_depois(tmp_path):
    original = tmp_path / "rede" / "modelo.docx"
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"modelos": [
        {"caminho": str(original), "nome": "Da rede", "ultimo_uso": ""}
    ]}), encoding="utf-8")
    assert Configuracao(config).modelos[0]["caminho"] == str(original)
    original.parent.mkdir()
    modelo_word(original)
    guardado = Configuracao(config).modelos[0]
    assert guardado["nome"] == "Da rede"
    assert guardado["caminho"] == str(tmp_path / "modelos" / "modelo.docx")
    assert json.loads(config.read_text(encoding="utf-8"))["modelos"][0] == guardado


def test_adicionar_modelo_valida_marcadores(tmp_path):
    valido, invalido = tmp_path / "valido.docx", tmp_path / "invalido.docx"
    modelo_word(valido)
    modelo_word(invalido, quantidade=8)
    api = API(Configuracao(tmp_path / "config.json"))
    escolhas = iter([(str(invalido),), (str(valido),), None])
    api._janela = SimpleNamespace(create_file_dialog=lambda *_args, **_kwargs: next(escolhas))
    with pytest.raises(ValueError, match="exatamente 9"):
        api.adicionar_modelo()
    assert api.iniciar()["modelos"] == []
    assert api.adicionar_modelo()["nome"] == "valido"
    assert api.adicionar_modelo() is None
    assert len(api.iniciar()["modelos"]) == 1


def test_dois_modelos_em_paralelo_informam_o_que_nao_buscam(tmp_path):
    completo, reduzido, ausente = (tmp_path / f"{nome}.docx" for nome in ("um", "dois", "ausente"))
    modelo_word(completo)
    documento = Document()
    documento.add_paragraph(" ".join(
        "{{" + campo.upper() + "}}" for campo in oficio.CAMPOS if campo not in ("evento", "uc")
    ))
    documento.save(reduzido)
    config = Configuracao(tmp_path / "config.json")
    completo, reduzido = (
        config.incluir_modelo(str(caminho))["caminho"] for caminho in (completo, reduzido)
    )
    config.modelos.append({"caminho": str(ausente), "nome": "ausente", "ultimo_uso": ""})
    api = API(config)
    assert [modelo["nao_busca"] for modelo in api.iniciar()["modelos"]] == [[], ["evento", "uc"], None]
    config.salvar()
    assert "nao_busca" not in config.caminho.read_text(encoding="utf-8")

    config.dados["pasta"] = str(tmp_path)
    valores = {campo: f"valor-{campo}" for campo in oficio.CAMPOS} | {"data": "22/12/2026"}
    for caminho, tem_uc in ((completo, True), (reduzido, False)):
        destino = api.gerar(caminho, valores, f"saida {Path(caminho).stem}")["destino"]
        texto = "\n".join(p.text for p in Document(destino).paragraphs)
        assert ("valor-uc" in texto, "valor-evento" in texto) == (tem_uc, tem_uc)
        assert "valor-autor" in texto and oficio.MARCADOR not in texto


def test_previa_retem_formatacao_e_mapeia_campos(tmp_path):
    caminho = tmp_path / "modelo.docx"
    modelo_word(caminho)
    previa = oficio.previa(caminho)
    trechos = [trecho for paragrafo in previa for trecho in paragrafo["trechos"]]
    campos = [trecho["campo"] for trecho in trechos if "campo" in trecho]
    assert campos[:5] == ["numero_oficio", "ano", "ano", "sgd", "data"]
    assert [campo for campo in campos[5:] if campo != "tipo_documento"] == list(oficio.CAMPOS)
    assert "tipo_documento" in campos
    assert previa[3]["alinhamento"] == "right"
    assert previa[3]["trechos"][-1] == {"campo": "juizo", "negrito": True, "italico": True}
    valores = {"juizo": "Juízo fictício", "chave": "PREENCHER"}
    assert [campo for campo in campos if not campo_vazio(valores.get(campo, ""))] == ["juizo"]
    assert campo_vazio(valores["chave"])


def test_importar_pdf_e_reler_da_mesma_origem(tmp_path):
    pdf = PAGINAS / f"decisao-10-{PRIMEIRO_PROCESSO}.pdf"
    api = API(Configuracao(tmp_path / "config.json"), simulador=True)
    api._janela = SimpleNamespace(create_file_dialog=lambda *_args, **_kwargs: (str(pdf),))
    dados = api.importar_pdf()
    assert dados["nome"] == pdf.name
    assert dados["tamanho"] == pdf.stat().st_size
    assert dados["paginas"] > 0
    assert dados["pesquisavel"]
    valores = api.ler([], True)["valores"]
    assert valores["evento"] == "10"
    assert valores["autos"] == "0000456-00.2026.8.27.0000"
    assert valores["dispositivo"].startswith("Ante o exposto")


def test_ler_aba_e_pdf_juntos(tmp_path, monkeypatch):
    pdf = PAGINAS / f"decisao-10-{PRIMEIRO_PROCESSO}.pdf"
    api = API(Configuracao(tmp_path / "config.json"), simulador=True)
    api._janela = SimpleNamespace(create_file_dialog=lambda *_args, **_kwargs: (str(pdf),))
    api.importar_pdf()
    pagina = (Path(__file__).parent / "fixtures/processo.txt").read_text(encoding="utf-8")
    autos = "0000456-00.2026.8.27.0000"
    detalhes = pagina.replace("0000001-00.2026.8.27.0001", autos)
    monkeypatch.setattr(eproc, "ler_processo", lambda **_: (detalhes, {}, "", "12"))
    aba = api.ler(["aba"], False)["valores"]
    juntos = api.ler(["aba"], True)["valores"]
    assert juntos["autos"] == autos
    assert juntos["chave"] == aba["chave"]
    assert juntos["evento"] == aba["evento"]
    assert juntos["dispositivo"].startswith("Ante o exposto")
    novos = api.ler(["aba"], True, {"dispositivo": "Valor revisado"})["valores"]
    assert "dispositivo" not in novos

    monkeypatch.setattr(eproc, "ler_processo", lambda **_: (pagina, {}, "", None))
    with pytest.raises(ValueError, match="processos diferentes"):
        api.ler(["aba"], True)


@pytest.mark.parametrize("origem", ["chrome", "pdf"])
def test_outro_pdf_completa_pendencias_e_preserva_origem(origem, tmp_path, monkeypatch):
    from pypdf import PdfWriter

    pagina = (Path(__file__).parent / "fixtures/processo.txt").read_text(encoding="utf-8")
    monkeypatch.setattr(eproc, "ler_processo", lambda **_: (pagina, {}, "", None))
    decisao = PAGINAS / f"decisao-10-{PRIMEIRO_PROCESSO}.pdf"
    principal = tmp_path / "processo.pdf"
    principal.touch()
    ler_pdf_local = eproc.ler_pdf_local

    def ler_pdf(caminho):
        if caminho == principal:
            return {"pesquisavel": True}, (pagina, {}, "", None)
        return ler_pdf_local(caminho)

    monkeypatch.setattr(eproc, "ler_pdf_local", ler_pdf)
    vazio = tmp_path / "vazio.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(vazio)
    escolhas = iter(([str(principal)] if origem == "pdf" else []) + [str(decisao), str(vazio)])
    api = API(Configuracao(None), simulador=True)
    api._janela = SimpleNamespace(create_file_dialog=lambda *_args, **_kwargs: (next(escolhas),))
    if origem == "pdf":
        api.importar_pdf()
    abas = ["aba"] if origem == "chrome" else []
    lidos = api.ler(abas, origem == "pdf")["valores"]
    assert lidos["autos"] == "0000001-00.2026.8.27.0001"
    atuais = dict.fromkeys(oficio.CAMPOS, "") | lidos | {
        "autor": "Autor fictício revisado", "dispositivo": oficio.MARCADOR,
    }
    novos = api.ler_outro_pdf(atuais)["valores"]
    assert novos["dispositivo"].startswith("Ante o exposto")
    assert novos["uc"] == "000.000.010-00"
    assert (atuais | novos)["autor"] == "Autor fictício revisado"
    assert (atuais | novos)["autos"] == lidos["autos"]
    with pytest.raises(ValueError, match="não contém texto pesquisável"):
        api.ler_outro_pdf(atuais)
    assert api.ler(abas, origem == "pdf")["valores"] == lidos


def test_pdf_sem_texto_exibe_metadados(tmp_path):
    from pypdf import PdfWriter

    pdf = tmp_path / "vazio.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(pdf)
    dados, leitura = eproc.ler_pdf_local(pdf)
    assert dados["paginas"] == 1
    assert not dados["pesquisavel"]
    assert leitura is None


@pytest.mark.parametrize("frozen", [False, True])
@pytest.mark.parametrize("menu_iniciar", [False, True])
def test_atalhos_do_programa(tmp_path, monkeypatch, frozen, menu_iniciar):
    exe = tmp_path / "ALO.exe"
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    script = atalho.comando_atalho_programa(tmp_path, menu_iniciar=menu_iniciar)[-1]
    if menu_iniciar:
        assert r"Microsoft\Windows\Start Menu\Programs" in script
    else:
        assert "DesktopDirectory" in script
    destino = exe if frozen else tmp_path / ".venv" / "Scripts" / "pythonw.exe"
    assert f"$atalho.TargetPath = '{destino}'" in script
    argumentos = "" if frozen else "-m repetitivo.app"
    assert f"$atalho.Arguments = '{argumentos}'" in script


def test_comando_abrir_chrome(tmp_path):
    chrome = Path("Chrome de teste") / "chrome.exe"
    perfil = tmp_path / "Repetitivo" / "chrome-eproc"
    assert atalho.comando_abrir_chrome(chrome, perfil) == [
        str(chrome), "--remote-debugging-port=9222", f"--user-data-dir={perfil}",
    ]
    assert atalho.comando_abrir_chrome(chrome, perfil, "https://exemplo.test/")[-1] == "https://exemplo.test/"


def test_pagina_em_pdf_traz_autor_e_evento():
    from repetitivo.extracao import extrair_campos

    texto = (
        "Partes e Representantes\xa0\nAUTOR RÉU\n"
        "FULANO DE TAL FICTÍCIO  ( 000.000.000-00 )\xa0 - Pessoa Física\n"
        "\xa0ESTADO DO TOCANTINS  ( 00.000.000/0000-00 )\xa0 - Entidade\n"
        "Eventos\nEvento Data/Hora Descrição Usuário Documentos\n"
        "12\xa0 20/11/2026 01:00:22 Confirmada a citação\n"
        "10\xa0\n 11/11/2026\n13:54:07 Decisão - Concessão - Liminar 1\n DECDESPA1\xa0\xa0\n"
        "9\xa0\n 11/11/2026\n12:24:04 Conclusão para decisão\n"
    )
    campos = extrair_campos(texto, {}, "", None)
    assert campos["autor"] == "FULANO DE TAL FICTÍCIO"
    assert campos["documento"] == "000.000.000-00"
    assert campos["evento"] == "10"
