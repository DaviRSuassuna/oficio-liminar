import argparse
from dataclasses import asdict
from datetime import date
import json
import os
from pathlib import Path
from shutil import copyfile
import sys
from zipfile import BadZipFile

import webview
from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError

from . import atalho, eproc, oficio
from .extracao import extrair_campos
from .simulador import HOST


TITULO = "ALO · Assistente de Liminares e Ofícios"
ERROS_MODELO = (PackageNotFoundError, BadZipFile, XMLSyntaxError, OSError, KeyError)
DADOS_OFICIO = oficio.DADOS_OFICIO
RECURSOS = atalho.ICONE.parent


def campo_vazio(valor):
    return valor.strip() in ("", oficio.MARCADOR)


def proximo_numero(ultimo):
    if ultimo.isascii() and ultimo.isdecimal():
        return str(int(ultimo) + 1).zfill(len(ultimo))
    return ""


def campos_para_preencher(atuais, leitura):
    return {
        campo: valor for campo, valor in leitura.items()
        if valor and not campo_vazio(valor) and campo_vazio(atuais.get(campo, ""))
    }


def juntar_leituras(leituras):
    """Junta os campos lidos de várias abas; o primeiro valor encontrado vale."""
    juntos, autos = {}, []
    for campos in leituras:
        if campos.get("autos") and campos["autos"] not in autos:
            autos.append(campos["autos"])
        for campo, valor in campos.items():
            if valor and not campo_vazio(valor) and campo_vazio(juntos.get(campo) or ""):
                juntos[campo] = valor
    if len(autos) > 1:
        raise ValueError(
            f"As abas escolhidas são de processos diferentes ({', '.join(autos)}). "
            "Desmarque a aba que não é deste processo."
        )
    return juntos


class Configuracao:
    def __init__(self, caminho):
        self.caminho = caminho
        self.aviso = ""
        try:
            self.dados = json.loads(caminho.read_text(encoding="utf-8")) if caminho else {}
            if not isinstance(self.dados, dict):
                raise ValueError
        except FileNotFoundError:
            self.dados = {}
        except (OSError, ValueError):
            self.dados = {}
            self.aviso = "Não foi possível carregar a configuração salva."

        self.modelos = self.dados.setdefault("modelos", [])
        migrar = "modelo" in self.dados
        legado = self.dados.pop("modelo", "")
        if isinstance(legado, str) and legado and not self.buscar_modelo(legado):
            self.incluir_modelo(legado)
        if migrar:
            try:
                self.salvar()
            except RuntimeError as erro:
                self.aviso = str(erro)

    def buscar_modelo(self, caminho):
        return next((modelo for modelo in self.modelos
                     if Path(modelo["caminho"]) == Path(caminho)), None)

    def incluir_modelo(self, caminho):
        existente = self.buscar_modelo(caminho)
        if existente:
            return existente
        modelo = {"caminho": caminho, "nome": Path(caminho).stem, "ultimo_uso": ""}
        self.modelos.append(modelo)
        return modelo

    def salvar(self):
        if self.caminho is None:
            return
        try:
            self.caminho.parent.mkdir(parents=True, exist_ok=True)
            temporario = self.caminho.with_suffix(".tmp")
            temporario.write_text(json.dumps(self.dados, ensure_ascii=False), encoding="utf-8")
            temporario.replace(self.caminho)
        except OSError as erro:
            raise RuntimeError("Não foi possível salvar a configuração.") from erro

    def sugestoes(self):
        return {
            "numero_oficio": proximo_numero(self.dados.get("numero_oficio") or ""),
            "sgd": proximo_numero(self.dados.get("sgd") or ""),
            "data": date.today().strftime("%d/%m/%Y"),
        }


class API:
    def __init__(self, config, simulador=False):
        self._config = config
        self._simulador = simulador
        self._host = HOST if simulador else eproc.E_PROC_HOST
        self._observador_sgd = eproc.ObservadorSGD(self._host)
        self._janela = None
        self._pdf = None
        self._ultimo_destino = None

    def iniciar(self):
        if getattr(sys, "frozen", False) and "atalhos_primeira_execucao" not in self._config.dados:
            aceitar = self._janela.create_confirmation_dialog(
                TITULO, "Criar atalhos do programa na Área de Trabalho e no Menu Iniciar?"
            )
            self._config.dados["atalhos_primeira_execucao"] = aceitar
            self._config.salvar()
            if aceitar:
                try:
                    atalho.criar_atalho_programa()
                except RuntimeError as erro:
                    self._config.aviso = str(erro)
        return {
            "simulador": self._simulador, "modelos": self._config.modelos,
            "rotulos": DADOS_OFICIO | oficio.CAMPOS, "aviso": self._config.aviso,
        }

    def _escolher_arquivo(self, tipo):
        escolha = self._janela.create_file_dialog(webview.FileDialog.OPEN, file_types=(tipo,))
        return escolha[0] if escolha else None

    def adicionar_modelo(self):
        caminho = self._escolher_arquivo("Modelo Word (*.docx)")
        if caminho is None:
            return None
        try:
            oficio.validar_modelo(caminho)
        except ERROS_MODELO as erro:
            raise RuntimeError("Não foi possível abrir o modelo Word.") from erro
        modelo = self._config.incluir_modelo(caminho)
        self._config.salvar()
        return modelo

    def _modelo(self, caminho):
        modelo = self._config.buscar_modelo(caminho)
        if modelo is None:
            raise ValueError("Escolha um modelo Word salvo.")
        return modelo

    def renomear_modelo(self, caminho, nome):
        nome = nome.strip()
        if not nome:
            raise ValueError("Informe o nome do modelo.")
        self._modelo(caminho)["nome"] = nome
        self._config.salvar()

    def remover_modelo(self, caminho):
        self._config.modelos.remove(self._modelo(caminho))
        self._config.salvar()

    def listar_abas(self):
        return [asdict(aba) for aba in eproc.listar_abas(self._host)]

    def abrir_chrome(self):
        return atalho.abrir_chrome()

    def criar_atalhos_programa(self):
        atalho.criar_atalho_programa()
        return "Atalhos criados na Área de Trabalho e no Menu Iniciar."

    def abrir_guia_modelos(self):
        self._abrir_pdf_recurso("guia-modelos.pdf")

    def abrir_manual_usuario(self):
        self._abrir_pdf_recurso("manual-usuario.pdf")

    def _abrir_pdf_recurso(self, nome):
        pdf = RECURSOS / nome
        # O PyInstaller onefile remove os recursos extraídos quando o aplicativo fecha.
        pasta = Path(os.environ["LOCALAPPDATA"]) / "Repetitivo"
        pasta.mkdir(parents=True, exist_ok=True)
        copia = pasta / nome
        if not copia.exists() or copia.read_bytes() != pdf.read_bytes():
            copyfile(pdf, copia)
        os.startfile(copia)

    def salvar_modelo_exemplo(self):
        exemplo = RECURSOS / "modelo-exemplo.docx"
        escolha = self._janela.create_file_dialog(
            webview.FileDialog.SAVE, save_filename=exemplo.name, file_types=("Modelo Word (*.docx)",)
        )
        if escolha:
            destino = Path(escolha[0])
            if not destino.suffix:
                destino = destino.with_suffix(".docx")
            copyfile(exemplo, destino)
            return f"Modelo salvo em {destino}"
        return None

    def _ler_pdf_local(self, caminho):
        try:
            return eproc.ler_pdf_local(caminho)
        except OSError as erro:
            raise RuntimeError("Não foi possível abrir o PDF selecionado.") from erro

    def importar_pdf(self):
        caminho = self._escolher_arquivo("PDF (*.pdf)")
        if caminho is None:
            return None
        dados, _ = self._ler_pdf_local(Path(caminho))
        self._pdf = Path(caminho)
        return dados

    def ler_outro_pdf(self, atuais):
        caminho = self._escolher_arquivo("PDF (*.pdf)")
        if caminho is None:
            return None
        _, leitura = self._ler_pdf_local(Path(caminho))
        if leitura is None:
            raise ValueError("O PDF não contém texto pesquisável.")
        return {"valores": campos_para_preencher(atuais, extrair_campos(*leitura))}

    def ultimo_aviso_sgd(self, ano_esperado=None):
        return self._observador_sgd.ultimo_aviso(ano_esperado)

    def ler(self, origem, aba, atuais=None):
        if origem == "pdf":
            if self._pdf is None:
                raise ValueError("Escolha o PDF do processo.")
            _, leitura = self._ler_pdf_local(self._pdf)
            if leitura is None:
                raise ValueError("O PDF não contém texto pesquisável.")
            lidos = extrair_campos(*leitura)
        else:
            # Aceita uma aba ou várias (processo, decisão, PDF e SGD) e junta o que cada uma tem.
            abas = [aba] if isinstance(aba, str) else list(aba or [])
            if not abas:
                raise ValueError("Escolha ao menos uma aba do Chrome ou um PDF.")
            lidos = juntar_leituras(
                extrair_campos(*eproc.ler_processo(host=self._host, aba=item)) for item in abas
            )
        sugestoes = self._config.sugestoes()
        aviso = self.ultimo_aviso_sgd(sugestoes["data"][-4:])
        if aviso:
            lidos.update(numero_oficio=aviso["numero_oficio"], sgd=aviso["sgd"])
        atualizados = campos_para_preencher(atuais or dict.fromkeys(oficio.CAMPOS, ""), lidos)
        return {"valores": atualizados, "sugestoes": sugestoes, "aviso_sgd": aviso}

    def previa(self, caminho):
        modelo = self._modelo(caminho)
        try:
            return oficio.previa(modelo["caminho"], detalhes=True)
        except ERROS_MODELO as erro:
            raise RuntimeError("Não foi possível abrir o modelo Word.") from erro

    def escolher_pasta(self):
        escolha = self._janela.create_file_dialog(
            webview.FileDialog.FOLDER, directory=self._config.dados.get("pasta") or ""
        )
        if escolha:
            self._config.dados["pasta"] = escolha[0]
            self._config.salvar()
            return escolha[0]
        return None

    def abrir_pasta(self):
        pasta = self._config.dados.get("pasta") or self.escolher_pasta()
        if pasta:
            os.startfile(pasta)

    def abrir_oficio(self):
        if self._ultimo_destino is not None:
            os.startfile(self._ultimo_destino)

    def gerar(self, caminho, valores, nome):
        modelo = self._modelo(caminho)
        campos = {campo: valores.get(campo, "").strip() for campo in oficio.CAMPOS}
        dados = {campo: valores.get(campo, "").strip() for campo in DADOS_OFICIO}
        oficio.validar_data(dados["data"])
        pasta = self._config.dados.get("pasta") or self.escolher_pasta()
        if not pasta:
            return None
        destino = oficio.caminho_nomeado(pasta, nome)
        try:
            try:
                oficio.preencher(modelo["caminho"], campos, destino, **dados)
            except FileExistsError:
                if not self._janela.create_confirmation_dialog(TITULO, f"Substituir {destino.name}?"):
                    return None
                oficio.preencher(modelo["caminho"], campos, destino, sobrescrever=True, **dados)
        except ERROS_MODELO as erro:
            raise RuntimeError("Confira se o modelo e a pasta estão acessíveis.") from erro

        self._ultimo_destino = destino.resolve()
        for campo in ("numero_oficio", "sgd"):
            if dados[campo]:
                self._config.dados[campo] = dados[campo]
        modelo["ultimo_uso"] = date.today().isoformat()
        aviso = ""
        try:
            self._config.salvar()
        except RuntimeError as erro:
            aviso = str(erro)
        return {"destino": str(self._ultimo_destino), "modelo": modelo, "aviso": aviso}


def aplicar_icone(janela):
    # No Windows o pywebview ignora o parâmetro icon; sem isto a barra de tarefas mostra o ícone do Python.
    if sys.platform != "win32":
        return
    from System.Drawing import Icon

    janela.native.Icon = Icon(str(atalho.ICONE))


def main():
    parser = argparse.ArgumentParser(description=TITULO)
    parser.add_argument("--simulador", action="store_true", help="Aceita processos do simulador local")
    argumentos = parser.parse_args()
    appdata = os.environ.get("APPDATA")
    caminho = Path(appdata) / "Repetitivo" / "config.json" if appdata else None
    api = API(Configuracao(caminho), simulador=argumentos.simulador)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Repetitivo.OficioLiminar")
    pagina = Path(__file__).with_name("interface") / "index.html"
    api._janela = webview.create_window(
        TITULO, str(pagina), js_api=api, width=1280, height=810, min_size=(760, 620)
    )
    api._janela.events.before_show += aplicar_icone
    api._observador_sgd.iniciar()
    try:
        webview.start(gui="edgechromium")
    finally:
        api._observador_sgd.parar()


if __name__ == "__main__":
    main()
