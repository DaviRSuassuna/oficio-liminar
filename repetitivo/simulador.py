import errno
import socket
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit


HOST = "127.0.0.1"
PORTA = 8765
ROTA = "/eprocV2_prod_1grau/controlador.php"
TITULO_DECISAO_PDF = "Evento 10 - DECDESPA1"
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
        if url.path.startswith("/sgd"):
            self.enviar((PAGINAS / "sgd.html").read_bytes(), "text/html; charset=utf-8")
            return
        if numero not in PROCESSOS:
            self.send_error(404)
            return
        if url.path == ROTA and acao == ["acessar_pdf"] and evento == ["10"]:
            self.enviar((PAGINAS / f"decisao-10-{numero}.pdf").read_bytes(), "application/pdf")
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
        self.enviar(conteudo, "text/html; charset=utf-8")

    def enviar(self, conteudo, tipo):
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(conteudo)))
        self.end_headers()
        self.wfile.write(conteudo)

    def log_message(self, formato, *args):
        pass


class ServidorSimulado(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def url_processo(porta, numero):
    return f"http://{HOST}:{porta}{ROTA}?acao=processo_selecionar&num_processo={numero}"


@contextmanager
def servidor(porta=0):
    with ServidorSimulado((HOST, porta), PaginaSimulada) as http:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            yield url_processo(http.server_port, PRIMEIRO_PROCESSO)
        finally:
            http.shutdown()
            thread.join()


def main():
    try:
        with ServidorSimulado((HOST, PORTA), PaginaSimulada) as http:
            for numero in PROCESSOS:
                print(url_processo(PORTA, numero), flush=True)
            print(f"http://{HOST}:{PORTA}/sgd/", flush=True)
            http.serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError as erro:
        if erro.errno == errno.EADDRINUSE or getattr(erro, "winerror", None) in (10013, 10048):
            raise SystemExit(f"A porta {PORTA} já está ocupada.") from None
        raise


if __name__ == "__main__":
    main()
