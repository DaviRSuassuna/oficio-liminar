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


def separar_juizo_comarca(orgao):
    if not orgao:
        return None, None
    orgao = re.sub(r"(?i)^ju[ií]zo\b", "Juízo", " ".join(orgao.split()))
    partes = re.match(r"^(.*)\s+de\s+([A-ZÀ-Ú][A-Za-zÀ-ú '-]*)$", orgao)
    if partes:
        return partes[1], f"Comarca de {partes[2]}"
    return orgao, None


def tipo_documento(documento):
    digitos = re.sub(r"\D", "", documento or "")
    return {11: "CPF", 14: "CNPJ"}.get(len(digitos))


def parsear_autor_e_documento(bloco_autor, texto):
    if not bloco_autor:
        cabecalho = re.search(r"(?im)^([ \t]*)AUTOR\b[^\n]*", texto)
        if not cabecalho:
            return None, None
        bloco = re.split(r"(?im)^\s*(?:Eventos|RÉU\s*$)", texto[cabecalho.end():], maxsplit=1)[0]
        # Só corta por coluna no texto alinhado com espaços; no PDF cada parte vem na própria linha.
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
        r"(?im)^[ \t]*((?:Ju[ií]zo\b|(?:\d+ª?\s+)?Vara\b)[^\n]*)", cabecalho
    )
    juizo = orgao[1].strip() if orgao else None
    if juizo and not re.match(r"(?i)Ju[ií]zo\b", juizo):
        juizo = f"Juízo da {juizo}"
    dados = {"autos": identificar_autos(cabecalho), "orgao": juizo}
    if autor:
        dados["autor"] = autor[1].strip()
    return "", dados, texto, numero_evento


def identificar_evento_decisao(texto):
    # No PDF da página, cada evento começa com o número sozinho (ou seguido da data) numa linha.
    atual, encontrados = None, []
    for linha in (texto or "").splitlines():
        inicio = re.match(r"^\s*(\d{1,4})\s*(?:\d{2}/\d{2}/\d{4}.*)?$", linha)
        if inicio:
            atual = inicio[1]
        if "DECDESP" in linha and atual:
            encontrados.append(atual)
    return max(encontrados, key=int) if encontrados else None


def extrair_campos(texto_pagina, dados_dom, texto_decisao, evento):
    orgao = dados_dom.get("orgao")
    if not orgao:
        rotulo = re.search(
            r"(?im)^[ \t]*Órgão Julgador[ \t]*:?[ \t]*(?:[^\n]*\n[ \t\r\n]*)?"
            r"(Ju[ií]zo\b[^\n]*)",
            texto_pagina,
        )
        if rotulo:
            orgao = re.split(r"\t| {2,}", rotulo[1], maxsplit=1)[0]
    juizo, comarca = separar_juizo_comarca(orgao)
    autor, documento = parsear_autor_e_documento(dados_dom.get("autorBloco"), texto_pagina)
    return {
        "juizo": juizo,
        "comarca": comarca,
        "autos": identificar_autos(dados_dom.get("autos") or "") or identificar_autos(texto_pagina),
        "chave": identificar_chave(texto_pagina),
        "autor": autor or dados_dom.get("autor"),
        "documento": documento,
        "dispositivo": identificar_dispositivo(texto_decisao),
        "evento": evento or identificar_evento_decisao(texto_pagina),
        "uc": identificar_uc(texto_decisao),
    }
