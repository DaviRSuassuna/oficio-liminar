import re


AUTOS = r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b"
PARTES = re.compile(
    r"(?im)^[ \t]*([^\n()]+?)\s*\(\s*([\d./-]+)\s*\)"
    r"\s*-\s*Pessoa\s+(?:Física|Jurídica)\b"
)


def identificar_autos(texto):
    encontrado = re.search(AUTOS, texto)
    return encontrado[0] if encontrado else None


def identificar_chave(texto):
    encontrado = re.search(
        r"(?im)^[ \t]*chave do processo[ \t]*[:\-–—]?[ \t]*(?:\r?\n[ \t]*)?"
        r"([a-z0-9][a-z0-9./-]{3,})[ \t]*\r?$",
        texto,
    )
    return encontrado[1] if encontrado else None


COLUNAS = re.compile(r"\t| {2,}")


def valor_do_rotulo(rotulo, texto):
    """Valor do rótulo na página: ao lado dele ou na mesma coluna da linha de baixo."""
    padrao = re.compile(rf"^{rotulo}\s*:?\s*(.*)$", re.I)
    linhas = [linha.strip() for linha in (texto or "").splitlines()]
    linhas = [linha for linha in linhas if linha]
    for indice, linha in enumerate(linhas):
        colunas = [coluna.strip() for coluna in COLUNAS.split(linha)]
        for coluna, celula in enumerate(colunas):
            achado = padrao.match(celula)
            if not achado:
                continue
            if achado[1]:
                return achado[1]
            if indice + 1 < len(linhas):
                abaixo = [valor.strip() for valor in COLUNAS.split(linhas[indice + 1])]
                return abaixo[coluna] if coluna < len(abaixo) else abaixo[0]
    return None


def normalizar_juizo(orgao):
    # D1: o juízo é o Órgão Julgador inteiro, sem o rótulo. Às vezes o DOM devolve
    # o rótulo ("Órgão Julgador:") junto ou no lugar do valor.
    orgao = " ".join((orgao or "").split())
    orgao = re.sub(r"(?i)^Órgão\s+Julgador\s*:?\s*", "", orgao)
    if not re.match(r"(?i)(?:ju[ií]zo|\d+\s*[ªºa°]?\s+vara|vara)\b", orgao):
        return None
    if not re.match(r"(?i)ju[ií]zo\b", orgao):
        orgao = f"Juízo da {orgao}"
    return re.sub(r"(?i)^ju[ií]zo\b", "Juízo", orgao)


MINUSCULAS = {"a", "as", "o", "os", "e", "de", "da", "das", "do", "dos", "em", "na", "no", "por"}


def normalizar_classe(classe):
    classe = " ".join((classe or "").split())
    classe = re.sub(r"(?i)^Classe(?:\s+da\s+a[cç][aã]o)?\s*:?\s*", "", classe).strip(" :-")
    if classe.isupper():
        # O eproc mostra a classe em maiúsculas; no ofício ela fica como título.
        palavras = classe.lower().split()
        classe = " ".join(
            palavra if indice and palavra in MINUSCULAS else palavra[:1].upper() + palavra[1:]
            for indice, palavra in enumerate(palavras)
        )
    return classe or None


def identificar_classe(texto):
    # Página do processo: "Classe da ação" com o valor ao lado ou embaixo.
    classe = normalizar_classe(valor_do_rotulo(r"Classe\s+da\s+a[cç][aã]o", texto))
    if classe:
        return classe
    # Decisão: cabeçalho "PROCEDIMENTO COMUM CÍVEL Nº 0000000-00.2026.8.27.0000/TO".
    cabecalho = re.search(r"(?im)^[ \t]*([^\n\d]{3,}?)\s+N[ºo°]\s*" + AUTOS, texto or "")
    return normalizar_classe(cabecalho[1]) if cabecalho else None


def tipo_documento(documento):
    digitos = re.sub(r"\D", "", documento or "")
    return {11: "CPF", 14: "CNPJ"}.get(len(digitos))


def parsear_autor_e_documento(bloco_autor, texto):
    if not bloco_autor:
        cabecalho = re.search(r"(?im)^([ \t]*)AUTOR\b[^\n]*", texto)
        if not cabecalho:
            return None, None
        bloco = re.split(r"(?im)^\s*(?:Eventos|RÉU\s*$)", texto[cabecalho.end():], maxsplit=1)[0]
        # D4 e D5: no PDF, cada parte vem na própria linha, sem alinhamento por coluna.
        coluna_reu = re.search(r"(?i)(?:\t| {2,})RÉU\b", cabecalho[0])
        if coluna_reu:
            bloco = "\n".join(linha[:coluna_reu.start()] for linha in bloco.splitlines())
        bloco_autor = bloco
    for encontrado in PARTES.finditer(bloco_autor):
        nome, documento = encontrado.groups()
        if nome.strip().upper() != "ESTADO DO TOCANTINS" and tipo_documento(documento):
            return nome.strip(), documento
    return None, None


def identificar_dispositivo(texto):
    inicio = re.search(
        r"(?im)^[ \t]*(?:III[ \t]*[-–—][ \t]*)?DISPOSITIVO\b[ \t]*[:-]?",
        texto,
    )
    if inicio:
        corpo = texto[inicio.end():]
    else:
        inicio = re.search(r"(?im)^\s*(ante o exposto|diante do exposto|isto posto)\b", texto)
        if not inicio:
            return None
        corpo = texto[inicio.start():]
    corpo = re.split(
        r"(?im)^\s*(?:[^\W\d_][^\n,]*-TO,[ \t]*data certificada|"
        r"Documento eletr[oô]nico assinado)",
        corpo,
        maxsplit=1,
    )[0]
    ruido = re.compile(
        r"^(?:https?://|\d+/\d+$|Evento\s+\d+\s*[-–—]?\s*DECDESP|"
        r"\d{2}/\d{2}/\d{2,4},?\s+\d{2}:\d{2})",
        re.I,
    )
    linhas = [linha.strip() for linha in corpo.splitlines()]
    limpo = "\n".join(linha for linha in linhas if not ruido.match(linha))
    return re.sub(r"\n{3,}", "\n\n", limpo).strip() or None


def identificar_uc(texto):
    numeros = re.findall(
        r"\bunidade\s+consumidora\s*(?:\(UC\)\s*)?(?:n[ºo°]|número)?\s*"
        r"[:\-]?\s*(\d{3}\.\d{3}\.\d{3}-\d{2})\b",
        texto,
        re.I,
    )
    return ", ".join(dict.fromkeys(numeros)) or None


def classificar_texto_pdf(texto, titulo):
    evento = re.search(r"(?i)^Evento\s+(\d+)\s*[-–—]", titulo.strip())
    numero_evento = evento[1] if evento else None
    if not re.search(r"(?i)\bDISPOSITIVO\b|DESPACHO\s*/\s*DECISÃO", texto):
        return texto, {}, "", numero_evento

    cabecalho = re.split(
        r"(?im)^[ \t]*(?:DESPACHO\s*/\s*DECISÃO|I\s*[-–—]\s*RELATÓRIO|"
        r"(?:III\s*[-–—]\s*)?DISPOSITIVO)\b", texto, maxsplit=1,
    )[0]
    autor = re.search(r"(?im)^[ \t]*AUTOR(?:A)?[ \t]*:[ \t]*([^\n]+)", cabecalho)
    orgao = re.search(
        r"(?im)^[ \t]*((?:Ju[ií]zo\b|(?:\d+\s*[ªºa°]?\s+)?Vara\b)[^\n]*)", cabecalho
    )
    dados = {
        "autos": identificar_autos(cabecalho),
        "orgao": normalizar_juizo(orgao[1]) if orgao else None,
        "classe": identificar_classe(cabecalho),
    }
    if autor:
        dados["autor"] = autor[1].strip()
    return "", dados, texto, numero_evento


def eh_decisao(texto):
    """Título de decisão numa linha própria; petições só citam a palavra no meio do texto."""
    return bool(re.search(
        r"(?im)DESPACHO\s*/\s*DECISÃO|^[ \t]*(?:III[ \t]*[-–—][ \t]*)?DISPOSITIVO[ \t]*:?[ \t]*$", texto
    ))


def extrair_sgd(campos):
    """Sugestão de número do ofício na tela de cadastro do SGD."""
    for campo in campos:
        rotulo, valor = campo.get("rotulo") or "", campo.get("valor") or ""
        # "IDENTIFICAÇÃO: 18407/2026/GAB - GERAL" -> ofício nº 18407.
        if re.search(r"(?i)identifica[cç][aã]o", rotulo):
            numero = re.match(r"\s*(\d+)\s*/\s*\d{4}\b", valor)
            if numero:
                return {"numero_oficio": numero[1]}
    return {}


def ler_aviso_sgd(texto, ano_esperado=None):
    aviso = re.match(
        r"O DOCUMENTO (\d{4})\s*/\s*(\d{5})\s*/\s*(\d+) FOI INCLUÍDO COM SUCESSO\."
        r"\s*NÚMERO DE IDENTIFICAÇÃO AUTOMÁTICA:\s*(\d+)\s*/\s*(\d{4})\s*/\s*([A-Z0-9-]+)\b",
        " ".join(texto.split()),
        re.IGNORECASE,
    )
    if not aviso:
        return {}
    ano_sgd, orgao, sgd, numero_oficio, ano_oficio, unidade = aviso.groups()
    return conferir_sgd(ano_sgd, orgao, sgd, numero_oficio, ano_oficio, unidade, ano_esperado, "no aviso", "identificação automática")


def conferir_sgd(ano_sgd, orgao, sgd, numero_oficio, ano_oficio, unidade, ano_esperado=None,
                 fonte="na tela do SGD", identificacao="identificação"):
    conferir = []
    if ano_esperado is not None:
        for rotulo, ano in (("SGD", ano_sgd), (identificacao, ano_oficio)):
            if ano and ano != str(ano_esperado):
                conferir.append(f"Ano do campo {rotulo} {fonte} é {ano}. A data do ofício indica {ano_esperado}.")
    if orgao and orgao != "09069":
        conferir.append(f"Órgão do SGD {fonte} é {orgao}. O modelo usa 09069.")
    if unidade and unidade.upper() != "GAB":
        conferir.append(f"Unidade da identificação {fonte} é {unidade}. O modelo usa GAB.")
    resultado = {"conferir": conferir}
    if sgd:
        resultado["sgd"] = sgd
    if numero_oficio:
        resultado["numero_oficio"] = numero_oficio
    return resultado


def ler_numeros_sgd(texto, ano_esperado=None):
    """Qualquer tela do SGD: nº do documento AAAA/OOOOO/NNNNNN e identificação NNNNN/AAAA/UNIDADE."""
    texto = " ".join((texto or "").split())
    documentos = set(re.findall(r"\b(\d{4})\s*/\s*(\d{5})\s*/\s*(\d+)\b", texto))
    identificacoes = set(re.findall(r"\b(\d+)\s*/\s*(\d{4})\s*/\s*([A-Z]{2,}[A-Z0-9-]*)\b", texto))
    documento = documentos.pop() if len(documentos) == 1 else ("", "", "")
    identificacao = identificacoes.pop() if len(identificacoes) == 1 else ("", "", "")
    if not any(documento) and not any(identificacao):
        if documentos or identificacoes:
            return {"conferir": ["A tela do SGD mostra mais de um número. Abra a tela do documento certo."]}
        return {}
    ano_sgd, orgao, sgd = documento
    numero_oficio, ano_oficio, unidade = identificacao
    resultado = conferir_sgd(ano_sgd, orgao, sgd, numero_oficio, ano_oficio, unidade, ano_esperado)
    if len(documentos) > 0 or len(identificacoes) > 0:
        resultado["conferir"].append("A tela do SGD mostra mais de um número. Confira o nº do ofício e o SGD.")
    return resultado


def identificar_evento_decisao(texto):
    # D6: no PDF da página, o evento começa com o número sozinho ou seguido da data na mesma linha.
    atual, encontrados = None, []
    for linha in (texto or "").splitlines():
        inicio = re.match(r"^\s*(\d{1,4})\s*(?:\d{2}/\d{2}/\d{4}.*)?$", linha)
        if inicio:
            atual = inicio[1]
        if "DECDESP" in linha and atual:
            encontrados.append(atual)
    return max(encontrados, key=int) if encontrados else None


def extrair_campos(texto_pagina, dados_dom, texto_decisao, evento):
    juizo = normalizar_juizo(dados_dom.get("orgao")) or normalizar_juizo(
        valor_do_rotulo(r"Órgão\s+Julgador", texto_pagina)
    )
    if not juizo and texto_decisao:
        juizo = classificar_texto_pdf(texto_decisao, "")[1].get("orgao")
    classe = (
        normalizar_classe(dados_dom.get("classe")) or identificar_classe(texto_pagina)
        or identificar_classe(texto_decisao)
    )
    autor, documento = parsear_autor_e_documento(dados_dom.get("autorBloco"), texto_pagina)
    return {
        "juizo": juizo,
        "classe": classe,
        "autos": identificar_autos(dados_dom.get("autos") or "") or identificar_autos(texto_pagina),
        "chave": identificar_chave(texto_pagina),
        "autor": autor or dados_dom.get("autor"),
        "documento": documento,
        "dispositivo": identificar_dispositivo(texto_decisao),
        "evento": evento or identificar_evento_decisao(texto_pagina),
        "uc": identificar_uc(texto_decisao),
    } | {campo: dados_dom[campo] for campo in ("numero_oficio", "sgd") if dados_dom.get(campo)}
