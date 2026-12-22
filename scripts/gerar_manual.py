from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import sync_playwright


RAIZ = Path(__file__).resolve().parents[1]
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(RAIZ))

from repetitivo import atalho, eproc
from repetitivo.app import API, RECURSOS, TIPO_DOCUMENTOS, Configuracao
from repetitivo.simulador import PAGINAS, PRIMEIRO_PROCESSO, PROCESSOS, SEGUNDO_PROCESSO, servidor


class DialogosFicticios:
    def __init__(self, pasta):
        self.pasta = pasta
        self.documentos = [PAGINAS / f"decisao-10-{PRIMEIRO_PROCESSO}.pdf"]

    def create_file_dialog(self, _modo, *, file_types=(), **_opcoes):
        if file_types == ("Modelo Word (*.docx)",):
            return [str(RECURSOS / "modelo-exemplo.docx")]
        if file_types == (TIPO_DOCUMENTOS,):
            return [str(documento) for documento in self.documentos]
        return [str(self.pasta)]

    def create_confirmation_dialog(self, _titulo, _mensagem):
        return True


def capturar(pagina, api, dialogos, executor, pasta):
    def captura(nome):
        pagina.screenshot(path=pasta / nome, style="#status { visibility: hidden; }")

    def chamar(metodo, argumentos):
        # A leitura via CDP usa outro Playwright síncrono e precisa rodar em outra thread.
        resultado = executor.submit(getattr(api, metodo), *argumentos).result()
        if metodo == "gerar" and resultado:
            destino = Path(resultado["destino"])
            if not destino.is_file():
                raise RuntimeError("O ofício fictício não foi salvo.")
            resultado["destino"] = str(Path(r"C:\Exemplo\Oficios") / destino.name)
        return resultado

    pagina.expose_function("chamarAPI", chamar)
    pagina.goto((RAIZ / "repetitivo/interface/index.html").as_uri())
    pagina.evaluate("""metodos => {
        window.pywebview = { api: Object.fromEntries(metodos.map(
            metodo => [metodo, (...args) => window.chamarAPI(metodo, args)]
        )) };
        window.dispatchEvent(new Event("pywebviewready"));
    }""", ["iniciar", "listar_abas", "adicionar_modelo", "escolher_documentos", "ler",
           "ler_outros_documentos", "previa", "gerar", "ultimo_aviso_sgd", "pasta_saida"])

    pagina.locator("#adicionar-modelo").click()
    pagina.locator("#guia-chrome").click()
    pagina.locator(".aba").filter(has_text="Juízo, autos").first.wait_for()
    pagina.locator("#ler:enabled").wait_for()
    captura("inicio.png")

    pagina.locator("#config").click()
    pagina.get_by_text("não definida", exact=True).wait_for()
    captura("configuracoes.png")
    pagina.locator("#dialogo-config").get_by_role("button", name="Fechar").click()

    for marcada in pagina.locator(".aba input:checked").all():
        marcada.uncheck()
    autos = PROCESSOS[PRIMEIRO_PROCESSO][0]
    pagina.locator(".aba").filter(has_text=autos).locator("input").check()
    pagina.locator("#guia-documentos").click()
    decisao, = dialogos.documentos
    pagina.locator("#escolher-documentos").click()
    pagina.locator(".documento").get_by_text(decisao.name).wait_for()
    pagina.locator("#ler:enabled").wait_for()
    captura("documentos.png")
    pagina.locator("#ler").click()
    pagina.locator("#chips-topo").get_by_text(decisao.name, exact=False).wait_for()
    pagina.locator("#reler").click()
    pagina.locator("#reler:enabled").wait_for()
    pagina.locator("#inicio").click()
    pagina.locator("#guia-chrome").click()
    pagina.locator(".aba input:checked").uncheck()
    pagina.locator("#ler").click()
    pagina.locator("#revisao").wait_for()
    pagina.locator("#numero_oficio.pendente").wait_for()
    pagina.locator("#sgd.pendente").wait_for()
    pagina.locator('[data-editar="chave"].pendente').click()
    pagina.locator("#valor-editor.pendente").wait_for()
    captura("revisao.png")

    pagina.locator("#valor-editor").fill("TESTE202610")
    pagina.locator("#gerar").click()
    pagina.locator("#dialogo-gerado[open]").wait_for()
    captura("sucesso.png")

    pagina.locator("#dialogo-gerado").get_by_role("button", name="Fechar").click()
    pagina.locator("#inicio").click()
    pagina.locator("#guia-documentos").click()
    pagina.get_by_role("button", name=f"Tirar {decisao.name}").click()
    dialogos.documentos = [pasta / "pagina-processo.pdf"]
    pagina.locator("#escolher-documentos").click()
    pagina.locator(".documento").get_by_text("pagina-processo.pdf").wait_for()
    pagina.locator("#ler").click()
    pagina.locator('[data-editar="uc"].pendente').wait_for()
    autos_lidos = pagina.locator('[data-editar="autos"]')
    numero = autos_lidos.inner_text()
    dialogos.documentos = [decisao]
    pagina.locator("#ler-outro").click()
    pagina.locator('[data-editar="dispositivo"]:not(.pendente)').wait_for()
    pagina.locator('[data-editar="uc"]:not(.pendente)').click()
    if autos_lidos.inner_text() != numero:
        raise RuntimeError("A leitura da decisão alterou o número do processo.")
    captura("outro-documento.png")


def gerar_pdf(navegador, pasta):
    pagina = navegador.new_page()
    pagina.goto((pasta / "manual.html").as_uri())
    pagina.pdf(path=RAIZ / "docs/manual-usuario.pdf", prefer_css_page_size=True, print_background=True)
    pagina.close()
    shutil.copyfile(RAIZ / "docs/manual-usuario.pdf", RECURSOS / "manual-usuario.pdf")


MANUAL = r"""<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><title>Manual do usuário | ALO</title>
<style>
@page { size: A4; margin: 17mm 20mm; }
* { box-sizing: border-box; }
body { font: 11pt/1.4 "Segoe UI", Arial, sans-serif; color: #172b45; margin: 0; }
h1 { font-size: 24pt; margin: 0 0 6pt; }
h2 { font-size: 13pt; margin: 14pt 0 4pt; }
p { margin: 0 0 6pt; }
section + section { break-before: page; }
figure { margin: 8pt 0 12pt; }
img { display: block; width: 100%; border: 1px solid #d5dfe9; }
figcaption { font-size: 9pt; margin-top: 4pt; }
</style>
<section>
<h1>Manual do usuário</h1>
<p>O ALO (Assistente de Liminares e Ofícios) lê informações do processo no eproc e preenche o modelo Word do ofício. Confira os dados antes de enviar.</p>
<h2>Primeira execução e atalhos</h2>
<p>Abra <strong>Instalar.cmd</strong> no zip do ALO e escolha a pasta e os atalhos na Área de Trabalho e no Menu Iniciar. Depois, abra o ALO pelo atalho. Você também pode criar os atalhos em <strong>Configurações</strong>.</p>
<h2>Escolha o modelo e o processo</h2>
<p>Clique em <strong>Adicionar modelo</strong> e escolha o arquivo Word (.docx). Clique num modelo para escolhê-lo e ver o que ele busca. Use o lápis, ao lado de <strong>Modelos</strong>, para renomear ou remover itens da lista.</p>
<p>Em <strong>Abas do Chrome</strong>, clique em <strong>Abrir Chrome eproc</strong>. Acesse o eproc, entre com sua conta e abra os detalhes do processo. Volte ao programa, clique em <strong>Atualizar</strong> e marque as abas desejadas.</p>
<figure><img src="inicio.png" alt="Tela inicial com modelo e aba de processo selecionados"><figcaption>Modelo e aba selecionados. As capturas usam dados fictícios do simulador.</figcaption></figure>
</section>
<section>
<h1>Ler o processo</h1>
<p>Na guia <strong>Documentos</strong>, clique em <strong>Escolher documentos</strong> e selecione um ou vários arquivos PDF ou Word (.docx) do mesmo processo, como a página impressa e a decisão baixada. Você pode ler abas do Chrome, documentos ou ambos juntos. Os números nas guias mostram quantas fontes serão lidas. Depois, clique em <strong>Ler e conferir</strong>.</p>
<figure><img src="documentos.png" alt="Tela inicial com um documento escolhido"><figcaption>Decisão em PDF escolhida. A guia Abas do Chrome mostra quantas abas também serão lidas.</figcaption></figure>
<h2>O que cada origem traz</h2>
<p>A página do processo fornece juízo, número dos autos, autor, CPF ou CNPJ e evento. Pela aba do Chrome, o programa também tenta ler a chave e abrir a decisão. A decisão fornece a classe da ação, o dispositivo e a unidade consumidora (UC). Use abas e documentos do mesmo processo.</p>
<p>Ao salvar no SGD, o aviso preenche os dois números do ofício. Clique em OK no Chrome e confira na revisão se há divergências de ano, órgão ou unidade.</p>
<p>Na conferência, <strong>Reler abas</strong> consulta novamente as mesmas abas e os mesmos documentos. Para escolher outras fontes, clique em <strong>Início</strong>.</p>
</section>
<section>
<h1>Completar com outro documento</h1>
<p>Depois de ler a página do processo, clique em <strong>Ler outro documento</strong> na conferência e selecione a decisão. O programa pode preencher o dispositivo e a unidade consumidora (UC) quando estiverem pendentes, preserva os valores que você já conferiu e informa quais campos foram preenchidos pelo documento.</p>
<figure><img src="outro-documento.png" alt="Conferência após ler a decisão pelo botão Ler outro documento"><figcaption>Dispositivo e UC preenchidos com a decisão em PDF.</figcaption></figure>
</section>
<section>
<h1>Conferir e salvar</h1>
<p>Clique num trecho destacado da prévia para conferir ou editar. Use <strong>Próximo pendente</strong> para revisar os campos em falta. O nº do ofício e o final do SGD ficam pendentes até serem lidos ou preenchidos. A data sugerida é a de hoje.</p>
<figure><img src="revisao.png" alt="Conferência com a chave do processo destacada como pendente"><figcaption>A chave fica pendente ao ler somente a decisão em PDF.</figcaption></figure>
</section>
<section>
<h1>Gerar o ofício</h1>
<p>Confira o nome do arquivo e clique em <strong>Gerar ofício</strong>. Na primeira vez, escolha a pasta de saída. Depois, o programa usa essa pasta até você alterá-la.</p>
<figure><img src="sucesso.png" alt="Mensagem Ofício gerado com o caminho do arquivo"><figcaption>A confirmação mostra onde o Word foi salvo. Use <strong>Abrir ofício</strong> ou <strong>Abrir pasta</strong>.</figcaption></figure>
</section>
<section>
<h1>Configurações e problemas comuns</h1>
<p>Clique em <strong>Configurações</strong>, no alto da tela. A janela abre por cima da tela atual; feche no X para continuar.</p>
<figure><img src="configuracoes.png" alt="Janela de Configurações com pasta de saída, atalhos e ajuda"><figcaption>Em Configurações, você pode abrir ou alterar a pasta de saída, criar atalhos e acessar os materiais de ajuda.</figcaption></figure>
<h2>Chrome fechado ou aba ausente</h2>
<p>Clique em <strong>Abrir Chrome eproc</strong>. Abra os detalhes do processo nessa janela e clique em <strong>Atualizar</strong> no programa.</p>
<h2>Documento escaneado</h2>
<p>Se o documento só tem imagens, ele aparece como <strong>Sem texto para ler</strong> e fica fora da leitura. Use a aba do Chrome ou baixe uma versão com texto pesquisável.</p>
<h2>O Word saiu com PREENCHER</h2>
<p>O marcador indica que faltou um valor. Complete o campo na conferência e gere novamente, ou preencha o campo diretamente no Word antes de enviar.</p>
</section>
</html>"""


def main():
    chrome = atalho.localizar_chrome()
    if chrome is None:
        raise SystemExit("Google Chrome não foi encontrado.")

    with TemporaryDirectory() as temporaria, servidor() as url, sync_playwright() as playwright:
        pasta = Path(temporaria)
        config = Configuracao(pasta / "config.json")
        api = API(config, simulador=True)
        dialogos = DialogosFicticios(pasta)
        api._janela = dialogos
        chromium = playwright.chromium
        perfil = pasta / "chrome"
        with chromium.launch_persistent_context(
            perfil, executable_path=chrome, headless=True, args=["--remote-debugging-port=0"]
        ) as simulacao:
            simulacao.pages[0].goto(url)
            simulacao.pages[0].pdf(path=pasta / "pagina-processo.pdf")
            simulacao.new_page().goto(url.replace(PRIMEIRO_PROCESSO, SEGUNDO_PROCESSO))
            porta = (perfil / "DevToolsActivePort").read_text(encoding="utf-8").splitlines()[0]
            with patch.object(eproc, "CDP_URL", f"http://127.0.0.1:{porta}"):
                with chromium.launch(executable_path=chrome, headless=True) as navegador:
                    pagina = navegador.new_page(viewport={"width": 1280, "height": 810})
                    with ThreadPoolExecutor(max_workers=1) as executor:
                        capturar(pagina, api, dialogos, executor, pasta)
                    (pasta / "manual.html").write_text(MANUAL, encoding="utf-8")
                    gerar_pdf(navegador, pasta)


if __name__ == "__main__":
    main()
