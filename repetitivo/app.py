import argparse
from dataclasses import asdict
from datetime import date
import json
import os
from pathlib import Path
import re
from shutil import copyfile
import sys
from zipfile import BadZipFile

import webview
from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError

from . import atalho, eproc, oficio
from .extracao import eh_decisao, extrair_campos
from .simulador import HOST


TITULO = "ALO · Assistente de Liminares e Ofícios"
ERROS_MODELO = (PackageNotFoundError, BadZipFile, XMLSyntaxError, OSError, KeyError)
DADOS_OFICIO = oficio.DADOS_OFICIO
RECURSOS = atalho.ICONE.parent
TIPO_DOCUMENTOS = "Documentos (*.pdf;*.docx)"


def campo_vazio(valor):
    return valor.strip() in ("", oficio.MARCADOR)


def campos_para_preencher(atuais, leitura):
    return {
        campo: valor for campo, valor in leitura.items()
        if valor and not campo_vazio(valor) and campo_vazio(atuais.get(campo, ""))
    }


def juntar_leituras(leituras):
    """Junta os campos das fontes na ordem em que foram lidas."""
    juntos, autos = {}, []
    for campos in leituras:
        if campos.get("autos") and campos["autos"] not in autos:
            autos.append(campos["autos"])
        for campo, valor in campos.items():
            if valor and not campo_vazio(valor) and campo_vazio(juntos.get(campo) or ""):
                juntos[campo] = valor
    if len(autos) > 1:
        raise ValueError(
            f"As fontes escolhidas são de processos diferentes ({', '.join(autos)}). "
            "Selecione apenas abas e documentos do mesmo processo."
        )
    return juntos


class Configuracao:
    def __init__(self, caminho):
        self.caminho = caminho
        self.pasta_modelos = caminho.parent / "modelos" if caminho else None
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
            self.modelos.append(self._novo_modelo(legado))
        if any((self._numerar_modelos(), self._guardar_modelos_externos(), migrar)):
            try:
                self.salvar()
            except RuntimeError as erro:
                self.aviso = str(erro)

    def buscar_modelo(self, caminho):
        return next((modelo for modelo in self.modelos
                     if Path(modelo["caminho"]) == Path(caminho)), None)

    def _novo_modelo(self, caminho):
        return {"caminho": caminho, "nome": self._proximo_nome(), "ultimo_uso": ""}

    def _proximo_nome(self):
        nomes, numero = {modelo["nome"] for modelo in self.modelos}, 1
        while f"Modelo {numero}" in nomes:
            numero += 1
        return f"Modelo {numero}"

    def _numerar_modelos(self):
        """Troca por "Modelo N" os nomes que as versões anteriores tiravam do arquivo."""
        mudou = False
        for modelo in self.modelos:
            nome = modelo["nome"]
            if nome == Path(modelo["caminho"]).stem and not re.fullmatch(r"Modelo \d+", nome):
                modelo["nome"] = self._proximo_nome()
                mudou = True
        return mudou

    def _guardado(self, caminho):
        return self.pasta_modelos is not None and Path(caminho).parent == self.pasta_modelos

    def _copiar_modelo(self, caminho):
        """Copia o Word para a pasta do ALO, para o original poder ser apagado."""
        origem = Path(caminho)
        self.pasta_modelos.mkdir(parents=True, exist_ok=True)
        destino, numero = self.pasta_modelos / origem.name, 2
        while destino.exists():
            destino = self.pasta_modelos / f"{origem.stem} ({numero}){origem.suffix}"
            numero += 1
        temporario = destino.with_suffix(".tmp")
        copyfile(origem, temporario)
        temporario.replace(destino)
        return str(destino)

    def _guardar_modelos_externos(self):
        """Traz para a pasta do ALO os modelos salvos por versões que guardavam só o caminho."""
        mudou = False
        for modelo in self.modelos:
            if self.pasta_modelos is None or self._guardado(modelo["caminho"]):
                continue
            try:
                modelo["caminho"] = self._copiar_modelo(modelo["caminho"])
                mudou = True
            except OSError:
                pass  # Arquivo fora do alcance agora (pasta da rede, por exemplo): tenta na próxima abertura.
        return mudou

    def _modelo_igual(self, caminho):
        conteudo = Path(caminho).read_bytes()
        for modelo in self.modelos:
            try:
                if Path(modelo["caminho"]).read_bytes() == conteudo:
                    return modelo
            except OSError:
                continue
        return None

    def incluir_modelo(self, caminho):
        existente = self.buscar_modelo(caminho)
        if existente is None and self.pasta_modelos is not None:
            existente = self._modelo_igual(caminho)
        if existente:
            return existente
        modelo = self._novo_modelo(caminho)
        if self.pasta_modelos is not None:
            modelo["caminho"] = self._copiar_modelo(caminho)
        self.modelos.append(modelo)
        return modelo

    def remover_modelo(self, modelo):
        self.modelos.remove(modelo)
        self.salvar()
        if self._guardado(modelo["caminho"]):
            try:
                Path(modelo["caminho"]).unlink(missing_ok=True)
            except OSError:
                pass  # Aberto no Word: a cópia fica na pasta, mas o modelo já saiu da lista.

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
        return {"data": date.today().strftime("%d/%m/%Y")}


class API:
    def __init__(self, config, simulador=False):
        self._config = config
        self._simulador = simulador
        self._host = HOST if simulador else eproc.E_PROC_HOST
        self._observador_sgd = eproc.ObservadorSGD(self._host)
        self._janela = None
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
            "simulador": self._simulador,
            "modelos": [self._descrever(modelo) for modelo in self._config.modelos],
            "rotulos": DADOS_OFICIO | oficio.CAMPOS, "aviso": self._config.aviso,
        }

    def _descrever(self, modelo):
        """Copia o modelo com os campos do processo que ele não usa; None se o arquivo não abrir."""
        try:
            usados = oficio.previa(modelo["caminho"], detalhes=True)["campos"]
        except (*ERROS_MODELO, ValueError):
            return modelo | {"nao_busca": None}
        return modelo | {"nao_busca": [campo for campo in oficio.CAMPOS if campo not in usados]}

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
        try:
            modelo = self._config.incluir_modelo(caminho)
        except OSError as erro:
            raise RuntimeError("Não foi possível guardar a cópia do modelo no ALO.") from erro
        self._config.salvar()
        return self._descrever(modelo)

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
        modelo = self._modelo(caminho)
        if not self._janela.create_confirmation_dialog(
            TITULO, f"Remover {modelo['nome']}? A cópia guardada no ALO será apagada."
        ):
            return False
        self._config.remover_modelo(modelo)
        return True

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

    def _escolher_caminhos(self):
        return self._janela.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=True, file_types=(TIPO_DOCUMENTOS,)
        ) or ()

    def escolher_documentos(self):
        """Abre a escolha de PDF e Word; um arquivo com defeito não impede os outros."""
        documentos, falhas = [], []
        for caminho in map(Path, self._escolher_caminhos()):
            try:
                documentos.append(eproc.ler_documento_local(caminho)[0])
            except (OSError, RuntimeError):
                falhas.append(caminho.name)
        return {"documentos": documentos, "falhas": falhas}

    def _ler_documentos(self, caminhos):
        """Lê os documentos como (nome, texto, campos), com as decisões antes dos demais."""
        lidos = []
        for caminho in map(Path, caminhos):
            try:
                _, leitura = eproc.ler_documento_local(caminho)
            except (OSError, RuntimeError) as erro:
                raise RuntimeError(f"Não foi possível abrir {caminho.name}.") from erro
            if leitura is None:
                raise ValueError(f"{caminho.name} não contém texto pesquisável.")
            lidos.append((caminho.name, leitura[0] or leitura[2], extrair_campos(*leitura)))
        return sorted(lidos, key=lambda lido: not eh_decisao(lido[1]))

    def ler_outros_documentos(self, atuais):
        caminhos = self._escolher_caminhos()
        if not caminhos:
            return None
        lidos = juntar_leituras([campos for *_, campos in self._ler_documentos(caminhos)])
        return {"valores": campos_para_preencher(atuais, lidos)}

    def ultimo_aviso_sgd(self, ano_esperado=None):
        return self._observador_sgd.ultimo_aviso(ano_esperado)

    def ler(self, abas, documentos, atuais=None):
        if not abas and not documentos:
            raise ValueError("Escolha ao menos uma aba do Chrome ou um documento.")
        leituras = [
            extrair_campos(*eproc.ler_processo(host=self._host, aba=aba)) for aba in abas
        ]
        autos = next((campos["autos"] for campos in leituras if campos.get("autos")), None)
        for nome, texto, campos in self._ler_documentos(documentos):
            if campos["autos"] and autos and campos["autos"] != autos:
                # Petições citam outros processos; basta o documento também citar o processo lido.
                if autos not in texto:
                    raise ValueError(
                        f"As fontes escolhidas são de processos diferentes: {nome} é do processo "
                        f"{campos['autos']}, e as outras são do {autos}. Tire esse documento e leia de novo."
                    )
                campos["autos"] = autos
            autos = autos or campos["autos"]
            leituras.append(campos)
        lidos = juntar_leituras(leituras)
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

    def pasta_saida(self):
        return self._config.dados.get("pasta") or ""

    def escolher_pasta(self):
        escolha = self._janela.create_file_dialog(
            webview.FileDialog.FOLDER, directory=self.pasta_saida()
        )
        if escolha:
            self._config.dados["pasta"] = escolha[0]
            self._config.salvar()
            return escolha[0]
        return None

    def abrir_pasta(self):
        pasta = self.pasta_saida() or self.escolher_pasta()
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
        pasta = self.pasta_saida() or self.escolher_pasta()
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
    # Só no executável: rodando pelo pythonw, um ID explícito desliga a janela do atalho
    # que a abriu e a barra de tarefas volta a mostrar o ícone do Python.
    if sys.platform == "win32" and getattr(sys, "frozen", False):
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
