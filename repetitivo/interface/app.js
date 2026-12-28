"use strict";

const $ = id => document.getElementById(id);
const cabecalho = ["numero_oficio", "sgd", "data"];
const estado = {
  modelos: [], modelo: null, abas: [], selecionadas: new Set(), documentos: [], fontesLidas: null, expandido: null,
  rotulos: {}, valores: {}, previa: [], usados: [], nomeados: false,
  campo: null, ocupado: false, atualizando: false, versaoAviso: 0
};
const vazio = valor => !valor || ["", "PREENCHER"].includes(valor.trim());
const arquivo = caminho => caminho.split(/[\\/]/).pop();
const api = () => window.pywebview.api;

function elemento(tag, classe, texto) {
  const no = document.createElement(tag);
  if (classe) no.className = classe;
  if (texto !== undefined) no.textContent = texto;
  return no;
}

function botao(texto, acao, classe) {
  const no = elemento("button", classe, texto);
  no.onclick = acao;
  return no;
}

function icone(nome) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "icone");
  svg.setAttribute("aria-hidden", "true");
  svg.append(document.createElementNS("http://www.w3.org/2000/svg", "use"));
  svg.firstChild.setAttribute("href", "#i-" + nome);
  return svg;
}

let timer;
function status(texto, erro = false) {
  clearTimeout(timer);
  const no = $("status");
  no.textContent = texto;
  no.classList.toggle("erro", erro);
  no.hidePopover();  // Reabrir põe o aviso na frente de uma janela aberta.
  if (!texto) return;
  no.showPopover();
  timer = setTimeout(() => no.hidePopover(), erro ? 12000 : 4500);
}

async function executar(acao, controle) {
  if (controle) controle.disabled = true;
  try {
    await acao();
  } catch (erro) {
    status(erro.message || "Não foi possível concluir a operação.", true);
  } finally {
    if (controle) controle.disabled = false;
  }
}

function camposModelo(modelo) {
  if (!modelo.nao_busca) return [elemento("li", "fora", "Não foi possível abrir o arquivo do modelo")];
  return Object.keys(estado.rotulos).filter(campo => !cabecalho.includes(campo)).map(campo => {
    const fora = modelo.nao_busca.includes(campo);
    const item = elemento("li", fora ? "fora" : "");
    item.append(icone(fora ? "fechar" : "certo"), elemento("span", "", estado.rotulos[campo]));
    if (fora) item.append(elemento("small", "", "não busca"));
    return item;
  });
}

function mostrarModelos() {
  $("modelos").replaceChildren(...estado.modelos.map(modelo => {
    const escolhido = estado.modelo === modelo;
    const expandido = estado.expandido === modelo;
    const item = elemento("li", "modelo");
    const cabeca = botao("", () => {
      estado.expandido = expandido ? null : modelo;
      estado.modelo = modelo;
      mostrarModelos();
      atualizarSelecao();
      $("modelos").querySelector('[aria-pressed="true"]').focus();
    });
    cabeca.setAttribute("aria-pressed", escolhido);
    cabeca.setAttribute("aria-expanded", expandido);
    const marca = elemento("span", "marca");
    if (escolhido) marca.append(icone("certo"));
    cabeca.append(marca, elemento("strong", "", modelo.nome), icone("seta"));
    item.append(cabeca);
    if (expandido) {
      const campos = elemento("ul", "campos-modelo");
      campos.append(...camposModelo(modelo));
      item.append(campos);
    }
    return item;
  }));
}

function escolherModelo(modelo) {
  estado.modelo = estado.expandido = modelo;
  mostrarModelos();
  atualizarSelecao();
}

function mostrarGerenciador() {
  const itens = estado.modelos.map(modelo => {
    const linha = elemento("div", "modelo-gerenciar");
    const entrada = elemento("input");
    entrada.value = modelo.nome;
    entrada.setAttribute("aria-label", "Nome de " + modelo.nome);
    const salvar = botao("Renomear", () => executar(async () => {
      await api().renomear_modelo(modelo.caminho, entrada.value);
      modelo.nome = entrada.value.trim();
      mostrarModelos();
      atualizarSelecao();
      status("Modelo renomeado.");
    }, salvar));
    const remover = botao("Remover", () => executar(async () => {
      if (!await api().remover_modelo(modelo.caminho)) return;
      estado.modelos = estado.modelos.filter(item => item !== modelo);
      if (estado.modelo === modelo) escolherModelo(estado.modelos[0] || null);
      mostrarModelos();
      mostrarGerenciador();
      status("Modelo removido da lista.");
    }, remover));
    linha.append(entrada, salvar, remover, elemento("small", "", modelo.caminho));
    return linha;
  });
  $("lista-gerenciar").replaceChildren(...(itens.length ? itens : [elemento("p", "", "Nenhum modelo salvo.")]));
}

// Tipos de aba que o programa sabe ler. Várias podem ser marcadas ao mesmo tempo.
const tipoAba = aba => aba.eh_processo ? "processo" : aba.eh_decisao ? "decisao" :
  aba.eh_pdf ? "pdf" : aba.eh_sgd ? "sgd" : null;
const TIPOS_ABA = {
  processo: "Juízo, autos, chave e autor",
  decisao: "Decisão: classe, dispositivo e UC",
  pdf: "PDF aberto no Chrome",
  sgd: "SGD: números do ofício e do SGD",
};
const abaUtil = aba => Boolean(tipoAba(aba));
const abasSelecionadas = () => estado.abas.filter(aba => estado.selecionadas.has(aba.id));

function mostrarAbas() {
  const itens = estado.abas.map(aba => {
    const tipo = TIPOS_ABA[tipoAba(aba)];
    const item = elemento("label", "cartao aba");
    const selecionar = elemento("input");
    selecionar.type = "checkbox";
    selecionar.disabled = !tipo;
    selecionar.checked = estado.selecionadas.has(aba.id);
    selecionar.onchange = () => {
      if (selecionar.checked) estado.selecionadas.add(aba.id);
      else estado.selecionadas.delete(aba.id);
      atualizarSelecao();
    };
    const info = elemento("span", "info");
    const titulo = aba.eh_processo ? [aba.numero, aba.titulo].filter(Boolean).join(" · ") :
      aba.titulo + " (" + aba.dominio + ")";
    const nome = elemento("strong", "", titulo);
    nome.title = titulo;
    info.append(nome, elemento("small", "", tipo || "Esta aba não tem dados do ofício"));
    item.append(icone("navegador"), info, selecionar);
    const linha = elemento("li");
    linha.append(item);
    return linha;
  });
  $("abas").replaceChildren(...itens);
}

function selecaoInicial() {
  // Mantém o que já estava marcado; se nada sobrou, marca a primeira aba de cada tipo.
  const ids = new Set(estado.abas.filter(abaUtil).map(aba => aba.id));
  const mantidas = [...estado.selecionadas].filter(id => ids.has(id));
  if (mantidas.length) return new Set(mantidas);
  const primeiras = new Map();
  for (const aba of estado.abas) {
    const tipo = tipoAba(aba);
    if (tipo && !primeiras.has(tipo)) primeiras.set(tipo, aba.id);
  }
  return new Set(primeiras.values());
}

async function atualizarAbas() {
  if (estado.atualizando) return;
  estado.atualizando = true;
  $("atualizar").disabled = true;
  $("ajuda-chrome").textContent = "Buscando abas do Chrome…";
  atualizarSelecao();
  try {
    estado.abas = await api().listar_abas();
    estado.selecionadas = selecaoInicial();
    $("ajuda-chrome").textContent = estado.selecionadas.size ?
      "Marque todas as abas com dados do ofício: processo, decisão e SGD. Clique em Atualizar se faltar alguma." :
      "Abra o processo, a decisão e o SGD no Chrome e clique em Atualizar.";
  } catch (erro) {
    estado.abas = [];
    estado.selecionadas = new Set();
    const mensagem = erro.message || "";
    $("ajuda-chrome").textContent = mensagem.includes("Chrome eproc não está aberto") ?
      "Clique em Abrir Chrome eproc, abra o processo e depois clique em Atualizar." :
      mensagem || "Não foi possível listar as abas do Chrome.";
  } finally {
    estado.atualizando = false;
    $("atualizar").disabled = false;
    mostrarAbas();
    atualizarSelecao();
  }
}

function mostrarDocumentos() {
  const escolher = botao("", escolherDocumentos, "escolher");
  escolher.id = "escolher-documentos";
  const texto = elemento("span", "info");
  texto.append(elemento("strong", "", "Escolher documentos"), elemento("small", "", "PDF ou Word, um ou vários"));
  escolher.append(icone("mais"), texto);
  const primeiro = elemento("li");
  primeiro.append(escolher);
  const itens = estado.documentos.map(documento => {
    const word = documento.paginas === null;
    const detalhe = !documento.pesquisavel ? "Sem texto para ler" : word ? "Word" :
      documento.paginas + (documento.paginas === 1 ? " página" : " páginas");
    const item = elemento("li", "cartao documento" + (word ? " word" : "") + (documento.pesquisavel ? "" : " sem-texto"));
    const info = elemento("span", "info");
    const nome = elemento("strong", "", documento.nome);
    nome.title = documento.nome;
    info.append(nome, elemento("small", "", detalhe));
    const tirar = botao("", () => {
      estado.documentos = estado.documentos.filter(outro => outro !== documento);
      mostrarDocumentos();
      atualizarSelecao();
      $("escolher-documentos").focus();
    }, "so-icone");
    tirar.setAttribute("aria-label", "Tirar " + documento.nome);
    tirar.append(icone("fechar"));
    item.append(icone(documento.pesquisavel ? "documento" : "aviso"), info, tirar);
    return item;
  });
  $("documentos").replaceChildren(primeiro, ...itens);
  $("ajuda-documentos").hidden = estado.documentos.every(documento => documento.pesquisavel);
}

async function escolherDocumentos() {
  if (estado.ocupado) return;
  estado.ocupado = true;
  atualizarSelecao();
  const rotulo = $("escolher-documentos").querySelector("strong");
  rotulo.textContent = "Abrindo…";
  await executar(async () => {
    const { documentos, falhas } = await api().escolher_documentos();
    const caminhos = new Set(documentos.map(documento => documento.caminho));
    estado.documentos = estado.documentos.filter(documento => !caminhos.has(documento.caminho)).concat(documentos);
    if (falhas.length) status("Não foi possível abrir: " + falhas.join(", ") + ".", true);
  }, $("escolher-documentos"));
  estado.ocupado = false;
  mostrarDocumentos();
  atualizarSelecao();
}

function mostrarGuia(guia) {
  for (const nome of ["documentos", "chrome"]) {
    $("guia-" + nome).setAttribute("aria-pressed", nome === guia);
    $("painel-" + nome).hidden = nome !== guia;
  }
}

const documentosLegiveis = () => estado.documentos.filter(documento => documento.pesquisavel);

function chipsSelecao(marcadas, documentos) {
  const fontes = [estado.modelo?.nome, ...marcadas.map(aba =>
    aba.eh_processo ? "Processo " + (aba.numero || aba.titulo) : aba.titulo)];
  if (documentos.length) fontes.push(documentos.length === 1 ? documentos[0].nome : documentos.length + " documentos");
  return fontes.filter(Boolean);
}

function atualizarSelecao() {
  const marcadas = abasSelecionadas();
  $("chips-topo").replaceChildren(...(estado.fontesLidas?.chips || []).map(texto => {
    const chip = elemento("span", "chip", texto);
    chip.title = texto;
    return chip;
  }));
  $("guia-documentos").textContent = "Documentos (" + estado.documentos.length + ")";
  $("guia-chrome").textContent = "Abas do Chrome (" + marcadas.length + ")";
  const pronto = marcadas.length || documentosLegiveis().length;
  $("ler").disabled = !estado.modelo || !pronto || estado.ocupado;
}

const camposProcesso = () => estado.usados.filter(campo => !cabecalho.includes(campo));
const pendencias = () => estado.usados.filter(campo => vazio(estado.valores[campo]));

function tipoDocumento() {
  // X11: o documento de pessoa jurídica muda o rótulo do ofício para CNPJ.
  const tamanho = (estado.valores.documento || "").replace(/\D/g, "").length;
  if (tamanho === 14) return "CNPJ";
  return tamanho === 11 || !estado.nomeados ? "CPF" : "";
}

function valorPrevia(campo) {
  const data = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(estado.valores.data?.trim());
  const ano = data?.[3];
  const valor = estado.valores[campo];
  if (campo === "tipo_documento") return tipoDocumento();
  if (campo === "ano") return ano;
  if (estado.nomeados && campo === "sgd") {
    return ano && !vazio(valor) ? ano + "/09069/" + valor.trim() : "";
  }
  if (estado.nomeados && campo === "data") {
    const meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho",
      "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
    const mes = data && meses[Number(data[2]) - 1];
    return mes ? Number(data[1]) + " de " + mes + " de " + ano : "";
  }
  return valor;
}

function atualizarPrevia() {
  for (const trecho of $("papel").querySelectorAll("[data-campo]")) {
    const campo = trecho.dataset.campo;
    const valor = valorPrevia(campo);
    if (!estado.nomeados && ["tipo_documento", "ano"].includes(campo)) {
      trecho.textContent = valor || "…";
      continue;
    }
    trecho.textContent = vazio(valor) ? "⚠ pendente" : valor;
    if (campo === "dispositivo" && !vazio(valor)) {
      const blocos = [];
      for (const grupo of valor.split(/\r?\n[ \t]*\r?\n/)) {
        const linhas = grupo.split(/\r?\n/).map(linha => linha.trim()).filter(Boolean);
        linhas.forEach((linha, indice) => {
          const anterior = blocos.at(-1);
          if (indice && !anterior.endsWith(".") && /^\p{Ll}/u.test(linha)) {
            blocos[blocos.length - 1] += " " + linha;
          } else {
            blocos.push(linha);
          }
        });
      }
      trecho.textContent = blocos.join("\n\n");
    }
    trecho.classList.toggle("pendente", vazio(valor));
    const ativo = trecho.dataset.editar === estado.campo;
    trecho.classList.toggle("ativo", ativo);
    if (trecho.dataset.editar) trecho.setAttribute("aria-pressed", ativo);
  }
}

function montarPrevia() {
  const paragrafos = estado.previa.map(paragrafo => {
    const bloco = elemento("p");
    bloco.style.textAlign = paragrafo.alinhamento;
    for (const trecho of paragrafo.trechos) {
      const derivado = { tipo_documento: "documento", ano: "data" }[trecho.campo];
      const editar = derivado ? (estado.nomeados ? derivado : null) : trecho.campo;
      const no = editar ? botao("", () => selecionarCampo(editar, true), "trecho") :
        elemento("span", "", trecho.texto);
      if (trecho.campo) no.dataset.campo = trecho.campo;
      if (editar) {
        no.dataset.editar = editar;
        no.title = estado.rotulos[editar];
      }
      if (trecho.negrito) no.style.fontWeight = "bold";
      if (trecho.italico) no.style.fontStyle = "italic";
      bloco.append(no);
    }
    return bloco;
  });
  $("papel").replaceChildren(...paragrafos);
}

async function copiar(campo) {
  const valor = estado.valores[campo];
  if (vazio(valor)) return;
  const apoio = elemento("textarea");
  apoio.value = valor;
  apoio.style.position = "fixed";
  apoio.style.opacity = "0";
  document.body.append(apoio);
  const foco = document.activeElement;
  apoio.select();
  try {
    if (!document.execCommand("copy")) throw new Error("Não foi possível copiar o campo.");
    status("Campo copiado.");
  } finally {
    apoio.remove();
    foco?.focus({ preventScroll: true });
  }
}

function botaoCopiar(campo) {
  const no = botao("⧉", () => executar(() => copiar(campo)), "copiar");
  no.title = "Copiar " + estado.rotulos[campo];
  no.setAttribute("aria-label", no.title);
  no.disabled = vazio(estado.valores[campo]);
  return no;
}

function montarCampos() {
  const linhas = camposProcesso().map(campo => {
    const linha = elemento("div", "linha-campo");
    linha.dataset.campo = campo;
    const escolher = botao("", () => selecionarCampo(campo, true));
    const rotulo = estado.nomeados ? estado.rotulos[campo] :
      campo === "documento" ? tipoDocumento() : estado.rotulos[campo];
    escolher.append(elemento("span", "ponto"), elemento("span", "rotulo", rotulo), elemento("span", "valor"));
    linha.append(escolher, botaoCopiar(campo));
    return linha;
  });
  $("lidos").replaceChildren(...linhas);
}

function atualizarCampos() {
  for (const linha of $("lidos").children) {
    const campo = linha.dataset.campo;
    const valor = estado.valores[campo];
    const pendente = vazio(valor);
    if (!estado.nomeados && campo === "documento") linha.querySelector(".rotulo").textContent = tipoDocumento();
    linha.querySelector(".ponto").classList.toggle("pendente", pendente);
    const exibido = linha.querySelector(".valor");
    exibido.textContent = pendente ? "pendente" : valor;
    exibido.title = exibido.textContent;
    exibido.classList.toggle("pendente", pendente);
    linha.querySelector(".copiar").disabled = pendente;
  }
}

function atualizarEditor() {
  const faltantes = pendencias();
  const campo = estado.campo;
  $("contagem").textContent = faltantes.length;
  $("sem-pendencias").hidden = Boolean(campo) || faltantes.length > 0;
  $("editor").hidden = !campo;
  if (!campo) return;
  const pendente = faltantes.includes(campo);
  $("rotulo-editor").textContent = !estado.nomeados && campo === "documento" ?
    tipoDocumento() : estado.rotulos[campo];
  $("explicacao-editor").textContent = pendente ? "Preencha este campo manualmente." : "Confira ou edite o valor.";
  $("explicacao-editor").classList.toggle("pendente", pendente);
  $("posicao").textContent = pendente ? (faltantes.indexOf(campo) + 1) + " de " + faltantes.length : "";
  $("proximo").hidden = faltantes.length === 0;
  $("valor-editor").classList.toggle("pendente", pendente);
  $("entrada-editor").querySelector(".copiar").disabled = pendente;
}

function alterarCampo(campo, valor, origem) {
  estado.valores[campo] = valor;
  if (cabecalho.includes(campo) && origem !== $(campo)) $(campo).value = valor;
  if (campo === estado.campo && origem !== $("valor-editor")) $("valor-editor").value = valor;
  if (cabecalho.includes(campo)) $(campo).classList.toggle("pendente", vazio(valor));
  atualizarPrevia();
  atualizarEditor();
  atualizarCampos();
}

function selecionarCampo(campo, focar = false) {
  if (estado.campo !== campo || !$("valor-editor")) {
    estado.campo = campo;
    const entrada = elemento(campo === "dispositivo" ? "textarea" : "input");
    entrada.id = "valor-editor";
    entrada.value = vazio(estado.valores[campo]) ? "" : estado.valores[campo];
    entrada.addEventListener("input", () => alterarCampo(campo, entrada.value, entrada));
    $("entrada-editor").replaceChildren(entrada, botaoCopiar(campo));
  }
  atualizarEditor();
  atualizarPrevia();
  if (focar) {
    const alvo = cabecalho.includes(campo) ? $(campo) : $("valor-editor");
    alvo.focus();
  }
}

function mostrarRevisao(revisao) {
  $("selecao").hidden = revisao;
  $("revisao").hidden = !revisao;
  for (const id of ["inicio", "chips-topo", "reler", "ler-outro"]) $(id).hidden = !revisao;
}

function mostrarAvisoSGD(aviso) {
  $("aviso-sgd").hidden = !aviso.versao ||
    !estado.usados.some(campo => campo === "numero_oficio" || campo === "sgd");
  const lista = $("conferir-sgd");
  const avisos = aviso.conferir || [];
  if (lista.textContent !== avisos.join("")) {
    lista.replaceChildren(...avisos.map(texto => elemento("li", "", texto)));
  }
  lista.hidden = !avisos.length;
}

async function atualizarAvisoSGD() {
  try {
    if (!$("revisao").hidden && !estado.ocupado) {
      const data = estado.valores.data;
      const ano = /^\d{2}\/\d{2}\/(\d{4})$/.exec(data?.trim())?.[1] || null;
      const aviso = await api().ultimo_aviso_sgd(ano);
      if (!$("revisao").hidden && !estado.ocupado && data === estado.valores.data) {
        if (aviso.versao > estado.versaoAviso) {
          estado.versaoAviso = aviso.versao;
          for (const campo of ["numero_oficio", "sgd"]) alterarCampo(campo, aviso[campo]);
        }
        mostrarAvisoSGD(aviso);
      }
    }
  } finally {
    setTimeout(atualizarAvisoSGD, 3000);
  }
}

async function ler(releitura, outros = false) {
  if (estado.ocupado) return;
  estado.ocupado = true;
  $("selecao").inert = true;
  $("config").disabled = true;
  atualizarSelecao();
  $("ler-outro").disabled = $("reler").disabled = $("gerar").disabled = $("inicio").disabled = true;
  const controle = $(outros ? "ler-outro" : releitura ? "reler" : "ler");
  const rotulo = controle.textContent;
  controle.textContent = outros ? "Lendo documento…" : "Lendo…";
  try {
    const atuais = releitura ? Object.fromEntries(Object.keys(estado.rotulos)
      .filter(campo => !cabecalho.includes(campo)).map(campo => [campo, estado.valores[campo] || ""])) : null;
    let fontes = estado.fontesLidas;
    if (!releitura) {
      const marcadas = abasSelecionadas();
      const documentos = documentosLegiveis();
      fontes = {
        abas: marcadas.map(aba => aba.id), documentos: documentos.map(documento => documento.caminho),
        chips: chipsSelecao(marcadas, documentos),
      };
    }
    const resultado = outros ? await api().ler_outros_documentos(atuais) :
      await api().ler(fontes.abas, fontes.documentos, atuais);
    if (!resultado) return;
    let preenchidos = Object.keys(resultado.valores);
    if (releitura) {
      preenchidos = [];
      for (const [campo, valor] of Object.entries(resultado.valores)) {
        if (estado.versaoAviso && ["numero_oficio", "sgd"].includes(campo)) continue;
        if (!vazio(estado.valores[campo]) && !cabecalho.includes(campo)) continue;
        if (estado.valores[campo] === valor) continue;
        alterarCampo(campo, valor);
        preenchidos.push(campo);
      }
      if (preenchidos.includes("autos") && $("nome-arquivo").value === "Oficio - PREENCHER") {
        $("nome-arquivo").value = "Oficio - " + resultado.valores.autos;
      }
    } else {
      const previa = await api().previa(estado.modelo.caminho);
      estado.previa = previa.paragrafos;
      estado.usados = previa.campos;
      estado.nomeados = previa.nomeados;
      estado.fontesLidas = fontes;
      estado.valores = { numero_oficio: "", sgd: "", ...resultado.sugestoes, ...resultado.valores };
      const aviso = resultado.aviso_sgd || {};
      estado.versaoAviso = aviso.versao || 0;
      mostrarAvisoSGD(aviso);
      estado.campo = null;
      for (const campo of cabecalho) {
        $(campo).closest("label").hidden = !estado.usados.includes(campo);
        $(campo).value = estado.valores[campo];
        $(campo).classList.toggle("pendente", vazio(estado.valores[campo]));
      }
      const temDadosOficio = cabecalho.some(campo => estado.usados.includes(campo));
      $("titulo-dados-oficio").hidden = $("dados-oficio").hidden = !temDadosOficio;
      $("nome-arquivo").value = "Oficio - " + (estado.valores.autos || "PREENCHER");
      montarPrevia();
      montarCampos();
      atualizarCampos();
      mostrarRevisao(true);
      const primeiro = pendencias()[0];
      if (primeiro) selecionarCampo(primeiro, true);
      else {
        atualizarEditor();
        atualizarPrevia();
        $("nome-arquivo").focus();
      }
    }
    const novos = preenchidos.filter(campo => outros || estado.usados.includes(campo))
      .map(campo => estado.rotulos[campo]);
    const mensagem = outros ? "Campos lidos do documento: " : "Campos lidos: ";
    status(novos.length ? mensagem + novos.join(", ") + "." : "Nenhum campo novo preenchido.");
  } catch (erro) {
    status(erro.message || "Não foi possível ler o processo.", true);
  } finally {
    estado.ocupado = false;
    $("selecao").inert = false;
      $("config").disabled = false;
    controle.textContent = rotulo;
    $("ler-outro").disabled = $("reler").disabled = $("gerar").disabled = $("inicio").disabled = false;
    atualizarSelecao();
  }
}

function ligarAcao(id, acao) {
  const controle = $(id);
  controle.onclick = () => executar(async () => {
    const mensagem = await acao();
    if (mensagem) status(mensagem);
  }, controle);
}

$("inicio").onclick = () => {
  mostrarRevisao(false);
  mostrarModelos();
  $("ler").focus();
};
$("gerenciar").onclick = () => {
  mostrarGerenciador();
  $("dialogo-modelos").showModal();
};
$("atualizar").onclick = atualizarAbas;
$("guia-documentos").onclick = () => mostrarGuia("documentos");
$("guia-chrome").onclick = () => mostrarGuia("chrome");
$("adicionar-modelo").onclick = () => executar(async () => {
  const modelo = await api().adicionar_modelo();
  if (!modelo) return;
  if (!estado.modelos.some(item => item.caminho === modelo.caminho)) estado.modelos.push(modelo);
  escolherModelo(estado.modelos.find(item => item.caminho === modelo.caminho));
}, $("adicionar-modelo"));
$("ler").onclick = () => ler(false);
$("reler").onclick = () => ler(true);
$("ler-outro").onclick = () => ler(true, true);
$("proximo").onclick = () => {
  const faltantes = pendencias();
  selecionarCampo(faltantes[(faltantes.indexOf(estado.campo) + 1) % faltantes.length], true);
};
for (const campo of cabecalho) {
  const entrada = $(campo);
  entrada.addEventListener("focus", () => selecionarCampo(campo));
  entrada.addEventListener("input", () => alterarCampo(campo, entrada.value, entrada));
}
$("gerar").onclick = () => executar(async () => {
  $("config").disabled = true;
  $("inicio").disabled = $("reler").disabled = $("ler-outro").disabled = true;
  try {
    const valores = Object.fromEntries(estado.usados.map(campo => [campo, estado.valores[campo] || ""]));
    const resultado = await api().gerar(estado.modelo.caminho, valores, $("nome-arquivo").value);
    if (!resultado) return;
    Object.assign(estado.modelo, resultado.modelo);
    $("destino").textContent = [resultado.destino, resultado.aviso].filter(Boolean).join(" · ");
    $("dialogo-gerado").showModal();
  } finally {
    $("config").disabled = false;
    $("inicio").disabled = $("reler").disabled = $("ler-outro").disabled = false;
  }
}, $("gerar"));

ligarAcao("abrir-chrome", () => api().abrir_chrome());
async function mostrarPasta() {
  const pasta = await api().pasta_saida();
  $("caminho-pasta").textContent = pasta || "não definida";
}

$("config").onclick = () => executar(async () => {
  await mostrarPasta();
  $("dialogo-config").showModal();
});

ligarAcao("abrir-pasta", async () => {
  await api().abrir_pasta();
  await mostrarPasta();
});
ligarAcao("abrir-pasta-gerado", () => api().abrir_pasta());
ligarAcao("abrir-oficio", () => api().abrir_oficio());
ligarAcao("atalhos-programa", () => api().criar_atalhos_programa());
ligarAcao("guia-modelos", () => api().abrir_guia_modelos());
ligarAcao("manual-usuario", () => api().abrir_manual_usuario());
ligarAcao("modelo-exemplo", () => api().salvar_modelo_exemplo());

async function escolherPasta() {
  const pasta = await api().escolher_pasta();
  if (pasta) {
    $("caminho-pasta").textContent = pasta;
    return "Pasta de saída: " + pasta;
  }
}
ligarAcao("alterar-pasta", escolherPasta);
ligarAcao("pasta-revisao", escolherPasta);

window.addEventListener("pywebviewready", () => executar(async () => {
  const inicio = await api().iniciar();
  $("simulador").hidden = !inicio.simulador;
  estado.modelos = inicio.modelos;
  estado.rotulos = inicio.rotulos;
  escolherModelo(estado.modelos[0] || null);
  mostrarDocumentos();
  mostrarGuia("documentos");
  atualizarAvisoSGD();
  await atualizarAbas();
  if (inicio.aviso) status(inicio.aviso, true);
}), { once: true });
