"""Converte um modelo legado de ofício para marcadores com nome."""

import argparse
from pathlib import Path
import sys

from docx import Document

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from repetitivo import oficio


def converter(entrada, saida):
    documento = Document(entrada)
    if oficio.marcadores_nomeados(documento):
        raise ValueError("Escolha um modelo antigo com 9 marcadores PREENCHER.")
    marcadores = oficio.localizar_marcadores(documento)
    oficio.trocar_marcadores_legados(marcadores, lambda campo: "{{" + campo.upper() + "}}")
    oficio.preencher_cabecalho(
        documento, "{{NUMERO_OFICIO}}", "", None,
        data_previa="{{DATA}}", ano_previa="{{ANO}}", sgd_completo="{{SGD}}",
    )
    with Path(saida).open("xb") as arquivo:
        documento.save(arquivo)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("entrada", type=Path)
    parser.add_argument("saida", type=Path)
    args = parser.parse_args()
    try:
        converter(args.entrada, args.saida)
    except (ValueError, OSError) as erro:
        parser.exit(1, f"{erro}\n")


if __name__ == "__main__":
    main()
