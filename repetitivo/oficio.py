from pathlib import Path
import re

from docx import Document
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


def caminho_oficio(pasta, autos):
    autos = autos or MARCADOR
    if autos != MARCADOR and not re.fullmatch(AUTOS, autos):
        raise ValueError("Informe os autos no formato CNJ.")
    return Path(pasta) / f"Oficio - {autos}.docx"


def preencher(modelo, campos, destino, *, sobrescrever=False):
    documento = Document(modelo)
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

    for campo, (trecho, anterior) in zip(CAMPOS, marcadores):
        valor = campos.get(campo) or MARCADOR
        if campo == "documento" and tipo_documento(valor) == "CNPJ" and anterior is not None:
            anterior.text = re.sub(r"\bCPF\b", "CNPJ", anterior.text)
        trecho.text = trecho.text.replace(MARCADOR, valor)

    if Path(modelo).resolve() == Path(destino).resolve():
        raise ValueError("Escolha um destino diferente do arquivo modelo.")
    with Path(destino).open("wb" if sobrescrever else "xb") as arquivo:
        documento.save(arquivo)
