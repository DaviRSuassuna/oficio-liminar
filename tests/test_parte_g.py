import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH

from webview.util import parse_file_type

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
    assert [modelo["nome"] for modelo in api.iniciar()["modelos"]] == ["Modelo 1"]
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
    assert api.adicionar_modelo()["nome"] == "Modelo 1"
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


def decisao_word(caminho, autos="0000456-00.2026.8.27.0000"):
    documento = Document()
    documento.core_properties.title = "Evento 10 - DECDESPA1"
    documento.add_paragraph(f"PROCEDIMENTO COMUM CÍVEL Nº {autos}/TO")
    tabela = documento.add_table(rows=1, cols=2)
    tabela.cell(0, 0).text = "AUTOR: PESSOA FICTÍCIA"
    documento.add_paragraph("DESPACHO/DECISÃO")
    documento.add_paragraph("DISPOSITIVO")
    documento.add_paragraph("Ante o exposto, DEFIRO a unidade consumidora 000.000.010-00.")
    documento.save(caminho)


def peticao_word(caminho, *autos):
    documento = Document()
    for numero in autos:
        documento.add_paragraph(f"Processo nº {numero}")
    documento.add_paragraph("Com base no dispositivo legal, requer:")
    documento.add_paragraph("Ante o exposto, pede deferimento.")
    documento.save(caminho)


def test_escolher_varios_documentos_e_ler(tmp_path):
    pdf = PAGINAS / f"decisao-10-{PRIMEIRO_PROCESSO}.pdf"
    word, defeito = tmp_path / "decisao.docx", tmp_path / "defeito.docx"
    decisao_word(word)
    defeito.write_bytes(b"nao e Word")
    opcoes = {}

    def escolher(*_args, **kwargs):
        opcoes.update(kwargs)
        return str(pdf), str(defeito), str(word)

    api = API(Configuracao(tmp_path / "config.json"), simulador=True)
    api._janela = SimpleNamespace(create_file_dialog=escolher)
    escolha = api.escolher_documentos()
    assert opcoes["allow_multiple"]
    assert parse_file_type(opcoes["file_types"][0]) == ("Documentos", "*.pdf;*.docx")
    assert escolha["falhas"] == ["defeito.docx"]
    assert [documento["nome"] for documento in escolha["documentos"]] == [pdf.name, "decisao.docx"]
    assert escolha["documentos"][0]["paginas"] > 0 and escolha["documentos"][1]["paginas"] is None
    assert all(documento["pesquisavel"] for documento in escolha["documentos"])

    valores = api.ler([], [str(pdf)])["valores"]
    assert valores["evento"] == "10"
    assert valores["autos"] == "0000456-00.2026.8.27.0000"
    assert valores["dispositivo"].startswith("Ante o exposto")
    valores = api.ler([], [str(word)])["valores"]
    assert (valores["autos"], valores["evento"]) == ("0000456-00.2026.8.27.0000", "10")
    assert valores["classe"] == "Procedimento Comum Cível"
    assert valores["autor"] == "PESSOA FICTÍCIA"
    assert valores["uc"] == "000.000.010-00"
    with pytest.raises(RuntimeError, match="defeito.docx"):
        api.ler([], [str(defeito)])
    api._janela = SimpleNamespace(create_file_dialog=lambda *_args, **_kwargs: None)
    assert api.escolher_documentos() == {"documentos": [], "falhas": []}


def test_peticao_nao_substitui_decisao_e_pode_citar_outro_processo(tmp_path):
    autos, outro = "0000456-00.2026.8.27.0000", "0000999-00.2026.8.27.0000"
    decisao, peticao, alheia = (tmp_path / f"{nome}.docx" for nome in ("decisao", "peticao", "alheia"))
    decisao_word(decisao)
    peticao_word(peticao, outro, autos)
    peticao_word(alheia, outro)
    api = API(Configuracao(None), simulador=True)
    valores = api.ler([], [str(peticao), str(decisao)])["valores"]
    assert valores["autos"] == autos
    assert "DEFIRO" in valores["dispositivo"]
    with pytest.raises(ValueError, match="processos diferentes: alheia.docx"):
        api.ler([], [str(decisao), str(alheia)])


def test_modelos_recebem_nomes_numerados(tmp_path):
    caminhos = [tmp_path / f"{nome}.docx" for nome in ("LIMN - SEF", "Modelo 2", "outro")]
    for indice, caminho in enumerate(caminhos):
        modelo_word(caminho)
        documento = Document(caminho)
        documento.add_paragraph(str(indice))
        documento.save(caminho)
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"modelos": [
        {"caminho": str(caminhos[0]), "nome": "LIMN - SEF", "ultimo_uso": ""},
        {"caminho": str(caminhos[1]), "nome": "Modelo 2", "ultimo_uso": ""},
        {"caminho": str(tmp_path / "x.docx"), "nome": "Nome escolhido", "ultimo_uso": ""},
    ]}), encoding="utf-8")
    assert [m["nome"] for m in Configuracao(config).modelos] == ["Modelo 1", "Modelo 2", "Nome escolhido"]
    relido = Configuracao(config)
    assert relido.incluir_modelo(str(caminhos[2]))["nome"] == "Modelo 3"


def test_ler_aba_e_pdf_juntos(tmp_path, monkeypatch):
    pdf = PAGINAS / f"decisao-10-{PRIMEIRO_PROCESSO}.pdf"
    api = API(Configuracao(tmp_path / "config.json"), simulador=True)
    pagina = (Path(__file__).parent / "fixtures/processo.txt").read_text(encoding="utf-8")
    autos = "0000456-00.2026.8.27.0000"
    detalhes = pagina.replace("0000001-00.2026.8.27.0001", autos)
    monkeypatch.setattr(eproc, "ler_processo", lambda **_: (detalhes, {}, "", "12"))
    aba = api.ler(["aba"], [])["valores"]
    juntos = api.ler(["aba"], [str(pdf)])["valores"]
    assert juntos["autos"] == autos
    assert juntos["chave"] == aba["chave"]
    assert juntos["evento"] == aba["evento"]
    assert juntos["dispositivo"].startswith("Ante o exposto")
    novos = api.ler(["aba"], [str(pdf)], {"dispositivo": "Valor revisado"})["valores"]
    assert "dispositivo" not in novos

    monkeypatch.setattr(eproc, "ler_processo", lambda **_: (pagina, {}, "", None))
    with pytest.raises(ValueError, match="processos diferentes"):
        api.ler(["aba"], [str(pdf)])


@pytest.mark.parametrize("origem", ["chrome", "pdf"])
def test_outro_documento_completa_pendencias_e_preserva_origem(origem, tmp_path, monkeypatch):
    from pypdf import PdfWriter

    pagina = (Path(__file__).parent / "fixtures/processo.txt").read_text(encoding="utf-8")
    monkeypatch.setattr(eproc, "ler_processo", lambda **_: (pagina, {}, "", None))
    decisao = PAGINAS / f"decisao-10-{PRIMEIRO_PROCESSO}.pdf"
    principal = tmp_path / "processo.pdf"
    principal.touch()
    ler_documento_local = eproc.ler_documento_local

    def ler_documento(caminho):
        if caminho == principal:
            return {"pesquisavel": True}, (pagina, {}, "", None)
        return ler_documento_local(caminho)

    monkeypatch.setattr(eproc, "ler_documento_local", ler_documento)
    vazio = tmp_path / "vazio.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(vazio)
    escolhas = iter([str(decisao), str(vazio)])
    api = API(Configuracao(None), simulador=True)
    api._janela = SimpleNamespace(create_file_dialog=lambda *_args, **_kwargs: (next(escolhas),))
    abas = ["aba"] if origem == "chrome" else []
    documentos = [str(principal)] if origem == "pdf" else []
    lidos = api.ler(abas, documentos)["valores"]
    assert lidos["autos"] == "0000001-00.2026.8.27.0001"
    atuais = dict.fromkeys(oficio.CAMPOS, "") | lidos | {
        "autor": "Autor fictício revisado", "dispositivo": oficio.MARCADOR,
    }
    novos = api.ler_outros_documentos(atuais)["valores"]
    assert novos["dispositivo"].startswith("Ante o exposto")
    assert novos["uc"] == "000.000.010-00"
    assert (atuais | novos)["autor"] == "Autor fictício revisado"
    assert (atuais | novos)["autos"] == lidos["autos"]
    with pytest.raises(ValueError, match="não contém texto pesquisável"):
        api.ler_outros_documentos(atuais)
    assert api.ler(abas, documentos)["valores"] == lidos


def test_pdf_sem_texto_exibe_metadados(tmp_path):
    from pypdf import PdfWriter

    pdf = tmp_path / "vazio.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.write(pdf)
    dados, leitura = eproc.ler_documento_local(pdf)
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
