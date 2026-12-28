from copy import deepcopy
from datetime import datetime
from pathlib import Path
import re

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from .extracao import AUTOS, tipo_documento


CAMPOS = {
    "juizo": "Juízo",
    "classe": "Classe da ação",
    "autos": "Autos",
    "chave": "Chave do processo",
    "autor": "Autor",
    "documento": "CPF ou CNPJ",
    "dispositivo": "Dispositivo",
    "evento": "Evento",
    "uc": "Unidade consumidora",
}
MARCADOR = "PREENCHER"
DADOS_OFICIO = {"numero_oficio": "Nº do ofício", "sgd": "Nº SGD", "data": "Data"}
CAMPOS_NOMEADOS = (*CAMPOS, "tipo_documento", *DADOS_OFICIO, "ano")
MARCADORES_NOMEADOS = {f"{{{{{campo.upper()}}}}}": campo for campo in CAMPOS_NOMEADOS}
PADRAO_MARCADOR = re.compile(r"\{\{([^{}]*)\}\}")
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


def substituir_trechos(trechos, inicio, fim, valor, *, manter_extensao=True):
    posicao = 0
    mesma_extensao = manter_extensao and len(valor) == fim - inicio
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


def preencher_cabecalho(documento, numero_oficio, sgd, data, *, data_previa="", ano_previa="",
                        sgd_completo=""):
    ano = f"{data.year:04d}" if data else ano_previa
    for elemento in documento.element.body.xpath(".//w:p"):
        trechos = [Run(trecho, documento) for trecho in elemento.xpath("./w:r")]
        texto = "".join(trecho.text for trecho in trechos)
        if texto.lstrip().startswith("OFÍCIO Nº"):
            padrao = r"OFÍCIO Nº\s+(?P<numero>xx)/(?P<ano>[0-9]{4})-GAB/PGE"
            valores = [("ano", ano), ("numero", numero_oficio)]
        elif texto.lstrip().startswith("SGD Nº"):
            padrao = r"SGD Nº\s+(?P<completo>(?P<ano>[0-9]{4})/09069/(?P<numero>xx))"
            valores = [("completo", sgd_completo)] if sgd_completo else [("numero", sgd), ("ano", ano)]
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
    inicio = 0
    for atual in trechos:
        if atual._r is trecho._r:
            break
        inicio += len(atual.text)
    inicio += trecho.text.index(MARCADOR)
    preencher_span(paragrafo, trechos, inicio, inicio + len(MARCADOR), partes)


def preencher_span(paragrafo, trechos, inicio, fim, partes):
    sufixo = "".join(trecho.text for trecho in trechos)[fim:]
    if partes[-1].rstrip().endswith("."):
        ponto = re.match(r"[ \t]*\.(?!\.)", sufixo)
        if ponto:
            substituir_trechos(trechos, fim, fim + ponto.end(), "")
    if len(partes) == 1:
        substituir_trechos(trechos, inicio, fim, partes[0], manter_extensao=False)
        return

    posicao = 0
    for trecho in trechos:
        limite = posicao + len(trecho.text)
        if posicao <= inicio < limite:
            corte = inicio - posicao + len(partes[0])
            break
        posicao = limite
    substituir_trechos(trechos, inicio, fim, partes[0], manter_extensao=False)
    restante = trecho.text[corte:]
    trecho.text = trecho.text[:corte]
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
    origem = trecho._r
    sufixo_xml = []
    while origem.getparent() is not paragrafo._p:
        pai = origem.getparent()
        copia = deepcopy(pai)
        for filho in list(copia):
            copia.remove(filho)
        copia.extend(sufixo_xml)
        copia.extend(list(origem.itersiblings()))
        sufixo_xml = [copia]
        origem = pai
    ultimo._p.extend(sufixo_xml)
    ultimo._p.extend(list(origem.itersiblings()))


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


def paragrafos_modelo(documento):
    relacoes = documento.part.rels.values()
    for tipo in (RELATIONSHIP_TYPE.HEADER, None, RELATIONSHIP_TYPE.FOOTER):
        elementos = [rel.target_part.element for rel in relacoes if rel.reltype == tipo] if tipo else [
            documento.element.body
        ]
        for elemento in elementos:
            for paragrafo in elemento.xpath(".//w:p"):
                yield Paragraph(paragrafo, documento)


def trechos_paragrafo(paragrafo):
    return [
        Run(elemento, paragrafo) for elemento in paragrafo._p.xpath(".//w:r")
        if next(elemento.iterancestors(paragrafo._p.tag)) is paragrafo._p
    ]


def texto_de_logo(paragrafo):
    """Caixa de texto do cabeçalho ou rodapé: faz parte da logo e o Word a guarda em duas versões."""
    return bool(paragrafo._p.xpath("ancestor::w:txbxContent[ancestor::w:hdr or ancestor::w:ftr]"))


def marcadores_nomeados(documento):
    encontrados = []
    tem_legado = False
    for paragrafo in paragrafos_modelo(documento):
        trechos = trechos_paragrafo(paragrafo)
        texto = "".join(trecho.text for trecho in trechos)
        marcadores = list(PADRAO_MARCADOR.finditer(texto))
        if marcadores:
            encontrados.append((paragrafo, trechos, marcadores))
        if MARCADOR in PADRAO_MARCADOR.sub("", texto):
            tem_legado = True
    for _, _, marcadores in encontrados:
        for marcador in marcadores:
            if marcador[0] not in MARCADORES_NOMEADOS:
                validos = ", ".join(MARCADORES_NOMEADOS)
                raise ValueError(f"Marcador desconhecido: {marcador[0]}. Use: {validos}.")
    if encontrados and tem_legado:
        raise ValueError("O modelo mistura marcadores com nome e PREENCHER. Use apenas um modo.")
    return encontrados


def trocar_marcadores_legados(marcadores, nomear):
    for campo, (trecho, anterior) in zip(CAMPOS, marcadores):
        if campo == "documento" and anterior is not None:
            anterior.text = re.sub(r"\bCPF\b", nomear("tipo_documento"), anterior.text)
        trecho.text = trecho.text.replace(MARCADOR, nomear(campo))


def validar_modelo(modelo):
    documento = Document(modelo)
    if not marcadores_nomeados(documento):
        localizar_marcadores(documento)


def previa(modelo, *, detalhes=False):
    documento = Document(modelo)
    nomeados = marcadores_nomeados(documento)
    if nomeados:
        for _, trechos, marcadores in nomeados:
            for marcador in reversed(marcadores):
                substituir_trechos(trechos, *marcador.span(), marcador[0].lower(), manter_extensao=False)
        origem = paragrafos_modelo(documento)
    else:
        marcadores = localizar_marcadores(documento)
        preencher_cabecalho(
            documento, "{{numero_oficio}}", "{{sgd}}", None, data_previa="{{data}}", ano_previa="{{ano}}"
        )
        trocar_marcadores_legados(marcadores, lambda campo: "{{" + campo + "}}")
        origem = (Paragraph(elemento, documento) for elemento in documento.element.body.xpath(".//w:p"))

    paragrafos = []
    for paragrafo in origem:
        alinhamento = paragrafo.alignment
        if alinhamento is None:
            alinhamento = paragrafo.style.paragraph_format.alignment
        trechos = []
        runs = trechos_paragrafo(paragrafo) if nomeados else [
            Run(elemento, paragrafo) for elemento in paragrafo._p.xpath(".//w:r")
        ]
        for run in runs:
            for indice, texto in enumerate(re.split(r"\{\{([a-z_]+)\}\}", run.text)):
                if texto:
                    trechos.append({
                        "campo" if indice % 2 else "texto": texto,
                        "negrito": bool(run.bold if run.bold is not None else paragrafo.style.font.bold),
                        "italico": bool(run.italic if run.italic is not None else paragrafo.style.font.italic),
                    })
        if texto_de_logo(paragrafo) and not any("campo" in trecho for trecho in trechos):
            continue
        paragrafos.append({
            "alinhamento": {1: "center", 2: "right", 3: "justify"}.get(alinhamento, "left"),
            "trechos": trechos,
        })
    if not detalhes:
        return paragrafos
    usados = set(CAMPOS) | set(DADOS_OFICIO)
    if nomeados:
        usados = {
            trecho["campo"] for paragrafo in paragrafos for trecho in paragrafo["trechos"]
            if "campo" in trecho
        }
        if "tipo_documento" in usados:
            usados.add("documento")
        if usados & {"ano", "sgd"}:
            usados.add("data")
    return {
        "paragrafos": paragrafos,
        "nomeados": bool(nomeados),
        "campos": [campo for campo in (*DADOS_OFICIO, *CAMPOS) if campo in usados],
    }


def preencher_nomeados(nomeados, campos, numero_oficio, sgd, data):
    ano = f"{data.year:04d}" if data else ""
    sgd = sgd.strip()
    valores = campos | {
        "numero_oficio": numero_oficio,
        "sgd": f"{ano}/09069/{sgd}" if ano and sgd and sgd != MARCADOR else "",
        "ano": ano,
        "data": f"{data.day} de {MESES[data.month - 1]} de {ano}" if data else "",
        "tipo_documento": tipo_documento(campos.get("documento")),
    }
    for paragrafo, trechos, marcadores in nomeados:
        for marcador in reversed(marcadores):
            campo = MARCADORES_NOMEADOS[marcador[0]]
            valor = (valores.get(campo) or "").strip() or MARCADOR
            partes = paragrafos_dispositivo(valor) if campo == "dispositivo" else [valor]
            preencher_span(paragrafo, trechos, *marcador.span(), partes or [MARCADOR])
            trechos = trechos_paragrafo(paragrafo)


def preencher(modelo, campos, destino, numero_oficio="", sgd="", data="", *, sobrescrever=False):
    data = validar_data(data)
    documento = Document(modelo)
    nomeados = marcadores_nomeados(documento)
    if nomeados:
        preencher_nomeados(nomeados, campos, numero_oficio, sgd, data)
    else:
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
