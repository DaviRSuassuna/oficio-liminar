from copy import deepcopy
from datetime import datetime
from pathlib import Path
import re

from docx import Document
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from .extracao import AUTOS, tipo_documento


CAMPOS = {
    "juizo": "Juízo",
    "comarca": "Comarca",
    "autos": "Autos",
    "chave": "Chave do processo",
    "autor": "Autor",
    "documento": "CPF ou CNPJ",
    "dispositivo": "Dispositivo",
    "evento": "Evento",
    "uc": "Unidade consumidora",
}
MARCADOR = "PREENCHER"
MESES = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)


def caminho_oficio(pasta, autos):
    autos = autos or MARCADOR
    if autos != MARCADOR and not re.fullmatch(AUTOS, autos):
        raise ValueError("Informe os autos no formato CNJ.")
    return caminho_nomeado(pasta, f"Oficio - {autos}")


def caminho_nomeado(pasta, nome):
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", nome).strip().rstrip(".")
    if nome.lower().endswith(".docx"):
        nome = nome[:-5].rstrip(" .")
    if not nome:
        raise ValueError("Informe o nome do arquivo.")
    if re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]", nome.split(".")[0].rstrip(), re.I):
        raise ValueError("Informe um nome de arquivo válido no Windows.")
    return Path(pasta) / f"{nome}.docx"


def validar_data(data):
    if not data:
        return None
    try:
        if re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", data):
            return datetime.strptime(data, "%d/%m/%Y").date()
    except ValueError:
        pass
    raise ValueError("Informe uma data válida no formato dd/mm/aaaa.")


def substituir_trechos(trechos, inicio, fim, valor):
    posicao = 0
    mesma_extensao = len(valor) == fim - inicio
    for trecho in trechos:
        texto = trecho.text
        limite = posicao + len(texto)
        esquerda, direita = max(inicio, posicao), min(fim, limite)
        if esquerda < direita:
            if mesma_extensao:
                insercao = valor[esquerda - inicio:direita - inicio]
            else:
                insercao = valor if esquerda == inicio else ""
            trecho.text = texto[:esquerda - posicao] + insercao + texto[direita - posicao:]
        posicao = limite


def preencher_cabecalho(documento, numero_oficio, sgd, data, *, data_previa="", ano_previa=""):
    ano = f"{data.year:04d}" if data else ano_previa
    for elemento in documento.element.body.xpath(".//w:p"):
        trechos = [Run(trecho, documento) for trecho in elemento.xpath("./w:r")]
        texto = "".join(trecho.text for trecho in trechos)
        if texto.lstrip().startswith("OFÍCIO Nº"):
            padrao = r"OFÍCIO Nº\s+(?P<numero>xx)/(?P<ano>[0-9]{4})-GAB/PGE"
            valores = [("ano", ano), ("numero", numero_oficio)]
        elif texto.lstrip().startswith("SGD Nº"):
            padrao = r"SGD Nº\s+(?P<ano>[0-9]{4})/09069/(?P<numero>xx)"
            valores = [("numero", sgd), ("ano", ano)]
        elif (data or data_previa) and "Palmas," in texto:
            padrao = rf"Palmas,\s+(?P<data>[0-9]{{1,2}} de (?:{'|'.join(MESES)}) de [0-9]{{4}})"
            valores = [("data", data_previa or f"{data.day} de {MESES[data.month - 1]} de {ano}")]
        else:
            continue
        achado = re.search(padrao, texto)
        if achado:
            for grupo, valor in valores:
                if valor:
                    substituir_trechos(trechos, *achado.span(grupo), valor)


def paragrafos_dispositivo(valor):
    paragrafos = []
    for bloco in re.split(r"\n[ \t]*\n", valor.replace("\r\n", "\n")):
        linhas = (linha.strip() for linha in bloco.splitlines() if linha.strip())
        for indice, linha in enumerate(linhas):
            if indice and not paragrafos[-1].endswith(".") and linha[0].islower():
                paragrafos[-1] += " " + linha
            else:
                paragrafos.append(linha)
    return paragrafos


def preencher_marcador(documento, trecho, partes):
    paragrafo = Paragraph(trecho._r.getparent(), documento)
    trechos = [Run(elemento, paragrafo) for elemento in paragrafo._p.xpath(".//w:r")]
    indice = next(i for i, atual in enumerate(trechos) if atual._r is trecho._r)
    inicio = trecho.text.index(MARCADOR)
    fim = inicio + len(MARCADOR)
    sufixo = trecho.text[fim:] + "".join(atual.text for atual in trechos[indice + 1:])
    if partes[-1].rstrip().endswith("."):
        ponto = re.match(r"[ \t]*\.(?!\.)", sufixo)
        if ponto:
            substituir_trechos(trechos[indice:], fim, fim + ponto.end(), "")
    if len(partes) == 1:
        trecho.text = trecho.text.replace(MARCADOR, partes[0])
        return

    restante = trecho.text[fim:]
    trecho.text = trecho.text[:inicio] + partes[0]
    ultimo = paragrafo
    for parte in partes[1:]:
        novo = paragrafo.insert_paragraph_before()
        if paragrafo._p.pPr is not None:
            novo._p.append(deepcopy(paragrafo._p.pPr))
        run = novo.add_run(parte)
        if trecho._r.rPr is not None:
            run._r.insert(0, deepcopy(trecho._r.rPr))
        ultimo._p.addnext(novo._p)
        ultimo = novo
    run.text += restante
    for elemento in list(trecho._r.itersiblings()):
        ultimo._p.append(elemento)


def localizar_marcadores(documento):
    trechos = [Run(elemento, documento) for elemento in documento.element.body.xpath(".//w:r")]
    marcadores = [
        (trecho, trechos[indice - 1] if indice else None)
        for indice, trecho in enumerate(trechos)
        if MARCADOR in trecho.text
    ]
    if (
        len(marcadores) != len(CAMPOS)
        or any(trecho.text.count(MARCADOR) != 1 for trecho, _ in marcadores)
    ):
        raise ValueError("O modelo deve ter exatamente 9 marcadores PREENCHER, um por trecho.")

    return marcadores


def validar_modelo(modelo):
    localizar_marcadores(Document(modelo))


def previa(modelo):
    documento = Document(modelo)
    marcadores = localizar_marcadores(documento)
    preencher_cabecalho(
        documento, "{{numero_oficio}}", "{{sgd}}", None, data_previa="{{data}}", ano_previa="{{ano}}"
    )
    for campo, (trecho, anterior) in zip(CAMPOS, marcadores):
        if campo == "documento" and anterior is not None:
            anterior.text = re.sub(r"\bCPF\b", "{{tipo_documento}}", anterior.text)
        trecho.text = trecho.text.replace(MARCADOR, "{{" + campo + "}}")

    paragrafos = []
    for elemento in documento.element.body.xpath(".//w:p"):
        paragrafo = Paragraph(elemento, documento)
        alinhamento = paragrafo.alignment
        if alinhamento is None:
            alinhamento = paragrafo.style.paragraph_format.alignment
        trechos = []
        for elemento_run in elemento.xpath(".//w:r"):
            run = Run(elemento_run, paragrafo)
            for indice, texto in enumerate(re.split(r"\{\{([a-z_]+)\}\}", run.text)):
                if texto:
                    trechos.append({
                        "campo" if indice % 2 else "texto": texto,
                        "negrito": bool(run.bold if run.bold is not None else paragrafo.style.font.bold),
                        "italico": bool(run.italic if run.italic is not None else paragrafo.style.font.italic),
                    })
        paragrafos.append({
            "alinhamento": {1: "center", 2: "right", 3: "justify"}.get(alinhamento, "left"),
            "trechos": trechos,
        })
    return paragrafos


def preencher(modelo, campos, destino, numero_oficio="", sgd="", data="", *, sobrescrever=False):
    data = validar_data(data)
    documento = Document(modelo)
    marcadores = localizar_marcadores(documento)
    preencher_cabecalho(documento, numero_oficio, sgd, data)
    for campo, (trecho, anterior) in zip(CAMPOS, marcadores):
        valor = campos.get(campo) or MARCADOR
        if campo == "documento" and tipo_documento(valor) == "CNPJ" and anterior is not None:
            anterior.text = re.sub(r"\bCPF\b", "CNPJ", anterior.text)
        partes = paragrafos_dispositivo(valor) if campo == "dispositivo" else [valor]
        preencher_marcador(documento, trecho, partes or [MARCADOR])

    if Path(modelo).resolve() == Path(destino).resolve():
        raise ValueError("Escolha um destino diferente do arquivo modelo.")
    with Path(destino).open("wb" if sobrescrever else "xb") as arquivo:
        documento.save(arquivo)
