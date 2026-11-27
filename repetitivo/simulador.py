import json
import os
import socket
import subprocess
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from .eproc import CDP_URL, conectar_chrome


HOST = "127.0.0.1"
ROTA = "/eprocV2_prod_1grau/controlador.php"
PAGINAS = Path(__file__).resolve().parents[1] / "simulador"


PROCESSOS = {
    "00004560020268270000": ("0000456-00.2026.8.27.0000", "MARINA CENÁRIO FICTÍCIO", "000.000.010-00"),
    "00007890020268270000": ("0000789-00.2026.8.27.0000", "CAIO EXEMPLO FICTÍCIO", "000.000.020-00"),
}
PRIMEIRO_PROCESSO, SEGUNDO_PROCESSO = PROCESSOS


class PaginaSimulada(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        parametros = parse_qs(url.query)
        acao = parametros.get("acao")
        evento = parametros.get("evento")
        numero = parametros.get("num_processo", [PRIMEIRO_PROCESSO])[0]
        if numero not in PROCESSOS:
            self.send_error(404)
            return
        if url.path == ROTA and acao == ["processo_selecionar"]:
            pagina = "processo.html"
        elif url.path == ROTA and acao == ["acessar_documento"] and evento in (["4"], ["10"]):
            pagina = f"decisao-{evento[0]}.html"
        else:
            self.send_error(404)
            return

        autos, autor, uc = PROCESSOS[numero]
        html = (PAGINAS / pagina).read_text(encoding="utf-8")
        conteudo = (
            html.replace("{{autos}}", autos).replace("{{autor}}", autor)
            .replace("{{uc}}", uc).replace("{{num_processo}}", numero).encode("utf-8")
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(conteudo)))
        self.end_headers()
        self.wfile.write(conteudo)

    def log_message(self, formato, *args):
        pass


@contextmanager
def servidor():
    with ThreadingHTTPServer((HOST, 0), PaginaSimulada) as http:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            yield (
                f"http://{HOST}:{http.server_port}{ROTA}?acao=processo_selecionar"
                f"&num_processo={PRIMEIRO_PROCESSO}"
            )
        finally:
            http.shutdown()
            thread.join()


def localizar_chrome():
    for variavel in ("PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "LOCALAPPDATA"):
        pasta = os.environ.get(variavel)
        if pasta:
            caminho = Path(pasta) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if caminho.is_file():
                return caminho
    return None


@contextmanager
def abrir_chrome(executavel, url, *, headless=False, pasta_temporaria=None):
    porta = urlsplit(CDP_URL).port
    with socket.socket() as teste_porta:
        try:
            teste_porta.bind((HOST, porta))
        except OSError as erro:
            raise RuntimeError(f"A porta {porta} está indisponível para o simulador.") from erro

    with TemporaryDirectory(prefix="repetitivo-chrome-", dir=pasta_temporaria,
                            ignore_cleanup_errors=True) as perfil:
        argumentos = [
            str(executavel), f"--remote-debugging-port={porta}",
            f"--user-data-dir={perfil}", "--no-first-run", "--no-default-browser-check",
        ]
        if headless:
            argumentos.append("--headless")
        processo = subprocess.Popen([*argumentos, url])
        try:
            prazo = monotonic() + 15
            while monotonic() < prazo and processo.poll() is None:
                try:
                    with urlopen(f"{CDP_URL}/json/list", timeout=0.5) as resposta:
                        abas = json.load(resposta)
                    if any(aba.get("url") == url for aba in abas):
                        break
                except (OSError, ValueError):
                    pass
                sleep(0.1)
            else:
                raise RuntimeError("O Chrome não abriu a página simulada com depuração remota.")
            with conectar_chrome() as navegador:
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
