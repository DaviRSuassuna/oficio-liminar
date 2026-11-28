import json
import subprocess
from contextlib import contextmanager
from time import monotonic, sleep
from urllib.parse import urlsplit
from urllib.request import urlopen

import pytest
from docx import Document
from playwright.sync_api import sync_playwright

from repetitivo.app import API, Configuracao
from repetitivo.atalho import comando_atalho_programa, localizar_chrome
from repetitivo import eproc
from repetitivo.eproc import conectar_chrome, ler_processo, listar_abas
from repetitivo.extracao import extrair_campos
from repetitivo.oficio import CAMPOS, MARCADOR, caminho_oficio, preencher
from repetitivo.simulador import HOST, PRIMEIRO_PROCESSO, SEGUNDO_PROCESSO, servidor


@contextmanager
def abrir_chrome(executavel, url, perfil, monkeypatch):
    argumentos = [
        str(executavel), "--remote-debugging-port=0", "--headless",
        f"--user-data-dir={perfil}", "--no-first-run", "--no-default-browser-check",
    ]
    processo = subprocess.Popen([*argumentos, url])
    try:
        prazo = monotonic() + 15
        ultimo_erro = None
        while monotonic() < prazo and processo.poll() is None:
            try:
                porta = (perfil / "DevToolsActivePort").read_text(encoding="utf-8").splitlines()[0]
                cdp = f"http://{HOST}:{porta}"
                with urlopen(f"{cdp}/json/list", timeout=0.5) as resposta:
                    abas = json.load(resposta)
                if any(aba.get("url") == url for aba in abas):
                    break
            except (OSError, ValueError, IndexError) as erro:
                ultimo_erro = erro
            sleep(0.1)
        else:
            raise RuntimeError("O Chrome não abriu a página simulada com depuração remota.") from ultimo_erro
        monkeypatch.setattr(eproc, "CDP_URL", cdp)
        with conectar_chrome() as navegador:
            outra_aba = navegador.contexts[0].new_page()
            outra_aba.goto(f"{urlsplit(url).scheme}://{urlsplit(url).netloc}/")
            segunda_aba = navegador.contexts[0].new_page()
            segunda_url = url.replace(
                f"num_processo={PRIMEIRO_PROCESSO}", f"num_processo={SEGUNDO_PROCESSO}"
            )
            segunda_aba.goto(segunda_url, wait_until="domcontentloaded")
        yield
    finally:
        processo.terminate()
        try:
            processo.wait(timeout=5)
        except subprocess.TimeoutExpired:
            processo.kill()
            processo.wait()


def test_comando_atalho_programa(tmp_path):
    raiz = tmp_path / "Projeto do JP"
    comando = comando_atalho_programa(raiz)
    assert comando[0] == "powershell.exe"
    script = comando[-1]
    assert "Ofício Liminar.lnk" in script
    assert f"$atalho.TargetPath = '{raiz / '.venv' / 'Scripts' / 'pythonw.exe'}'" in script
    assert "$atalho.Arguments = '-m repetitivo.app'" in script
    assert f"$atalho.WorkingDirectory = '{raiz}'" in script
    assert f"$atalho.IconLocation = '{raiz / 'repetitivo' / 'recursos' / 'icone.ico'},0'" in script


def test_simulador_gera_oficio(tmp_path, monkeypatch):
    chrome = localizar_chrome()
    if chrome is None:
        pytest.skip("Chrome não encontrado nos caminhos padrão do Windows")

    with servidor() as url, abrir_chrome(chrome, url, tmp_path / "chrome", monkeypatch):
        abas = listar_abas(HOST)
        assert len(abas) == 3
        assert len({aba.id for aba in abas}) == 3
        assert [aba.eh_processo for aba in abas] == [True, True, False]
        assert abas[-1].numero is None
        assert abas[-1].rotulo.endswith(f" ({HOST})")
        with pytest.raises(RuntimeError, match="não é página de processo"):
            ler_processo(host=HOST, aba=abas[-1].id)
        assert listar_abas(HOST) == abas
        abas = abas[:2]
        assert {aba.numero for aba in abas} == {
            "0000456-00.2026.8.27.0000", "0000789-00.2026.8.27.0000"
        }
        assert all(aba.titulo == "Processo fictício" for aba in abas)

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

        with conectar_chrome() as navegador:
            contexto = navegador.contexts[0]
            processo = next(pagina for pagina in contexto.pages if pagina.url == url)
            with contexto.expect_page() as abertura:
                processo.get_by_role("link", name="Decisão em PDF").click()
            pdf = abertura.value
            pdf.wait_for_load_state("domcontentloaded")
        aba_pdf, = [aba for aba in listar_abas(HOST) if aba.eh_pdf]
        with conectar_chrome() as navegador:
            contexto = navegador.contexts[0]
            base = f"{urlsplit(url).scheme}://{urlsplit(url).netloc}"
            for endereco in (
                url.replace("processo_selecionar", "acessar_documento") + "&evento=10",
                base + "/sgd/",
            ):
                contexto.new_page().goto(endereco, wait_until="domcontentloaded")
        abas_lidas = listar_abas(HOST)
        decisao_html, = [aba for aba in abas_lidas if aba.eh_decisao]
        sgd, = [aba for aba in abas_lidas if aba.eh_sgd]
        api = API(Configuracao(None), simulador=True)
        juntos = api.ler("chrome", [por_numero["0000456-00.2026.8.27.0000"], decisao_html.id, sgd.id])
        assert juntos["valores"]["classe"] == "Procedimento Comum Cível"
        assert juntos["valores"]["numero_oficio"] == "18407"
        assert any(aba.id == decisao_html.id for aba in listar_abas(HOST))
        assert "sgd" not in juntos["valores"]
        with pytest.raises(ValueError, match="processos diferentes"):
            api.ler("chrome", [por_numero["0000789-00.2026.8.27.0000"], decisao_html.id])
        assert aba_pdf.rotulo.startswith("[PDF] ")
        campos_pdf = extrair_campos(*ler_processo(host=HOST, aba=aba_pdf.id))
        for chave in ("autos", "autor", "juizo", "classe", "uc", "evento"):
            assert campos_pdf[chave] == campos[chave]
        assert campos_pdf["dispositivo"].startswith("Ante o exposto")
        assert campos_pdf["dispositivo"].endswith("Intimem-se. Cumpra-se.")

    assert campos["dispositivo"].startswith("Ante o exposto")
    assert campos["dispositivo"].endswith("Intimem-se. Cumpra-se.")
    assert "000.000.010-00" in campos["dispositivo"]
    assert "data certificada" not in campos["dispositivo"]
    assert campos == {
        "juizo": "Juízo da 2ª Vara da Fazenda Pública de Vila Inventada",
        "classe": "Procedimento Comum Cível",
        "autos": "0000456-00.2026.8.27.0000",
        "chave": "TESTE202610",
        "autor": "MARINA CENÁRIO FICTÍCIO",
        "documento": "000.000.000-00",
        "dispositivo": campos["dispositivo"],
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
    esperado = []
    for campo, valor in campos.items():
        esperado += valor.split("\n\n") if campo == "dispositivo" else [valor]
    assert paragrafos == esperado


def test_simulador_mantem_aviso_sgd_aberto(tmp_path, monkeypatch):
    chrome = localizar_chrome()
    if chrome is None:
        pytest.skip("Chrome não encontrado nos caminhos padrão do Windows")

    perfil = tmp_path / "chrome"
    with servidor() as url, sync_playwright() as playwright:
        base = f"http://{urlsplit(url).netloc}/sgd/"
        with playwright.chromium.launch_persistent_context(
            perfil, executable_path=chrome, headless=True, args=["--remote-debugging-port=0"]
        ) as contexto:
            pagina = contexto.pages[0]
            pagina.goto(base)
            porta = (perfil / "DevToolsActivePort").read_text(encoding="utf-8").splitlines()[0]
            monkeypatch.setattr(eproc, "CDP_URL", f"http://{HOST}:{porta}")
            api = API(Configuracao(None), simulador=True)
            observador = api._observador_sgd
            observador.iniciar()
            try:
                assert observador.conectado.wait(8)
                clicar_e_conferir_aviso(pagina, api, 1, 0)
                nova = contexto.new_page()
                nova.goto(base + "?divergente")
                clicar_e_conferir_aviso(nova, api, 2, 2)
            finally:
                observador.parar()


def clicar_e_conferir_aviso(pagina, api, versao, divergencias):
    fechados = []
    pagina.on("dialogclosed", lambda dialogo: fechados.append(dialogo))
    with pagina.expect_event("dialog", timeout=5000) as abertura:
        pagina.locator("#salvar").evaluate("botao => { setTimeout(() => botao.click(), 0); }")
    prazo = monotonic() + 5
    while api.ultimo_aviso_sgd().get("versao", 0) < versao and monotonic() < prazo:
        sleep(0.05)
    aviso = api.ultimo_aviso_sgd(2026)
    assert aviso["versao"] == versao
    assert aviso["numero_oficio"] == "00123"
    assert aviso["sgd"] == "000045"
    assert len(aviso["conferir"]) == divergencias
    pagina.wait_for_timeout(100)
    assert not fechados
    with pagina.expect_event("dialogclosed", timeout=5000):
        abertura.value.accept()
