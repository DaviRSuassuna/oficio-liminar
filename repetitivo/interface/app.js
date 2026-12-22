"use strict";

const $ = id => document.getElementById(id);
const cabecalho = ["numero_oficio", "sgd", "data"];
const estado = {
  modelos: [], modelo: null, abas: [], selecionadas: new Set(), pdf: null, fontesLidas: null,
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

let timer;
function status(texto, erro = false) {
  clearTimeout(timer);
  const no = $("status");
  no.hidden = !texto;
  no.textContent = texto;
  no.classList.toggle("erro", erro);
  if (texto) timer = setTimeout(() => { no.hidden = true; }, erro ? 12000 : 4500);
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

function tempoDeUso(data) {
  if (!data) return "nunca usado";
  const hoje = new Date();
  const dias = Math.max(0, Math.round((Date.UTC(hoje.getFullYear(), hoje.getMonth(), hoje.getDate()) -
    Date.parse(data)) / 86400000));
  if (!dias) return "usado hoje";
  return dias === 1 ? "usado há 1 dia" : "usado há " + dias + " dias";
}

function resumoModelo(modelo) {
  if (!modelo.nao_busca) return "Não foi possível abrir o arquivo do modelo";
  if (!modelo.nao_busca.length) return "Busca todos os campos";
  return "Não busca: " + modelo.nao_busca.map(campo => estado.rotulos[campo]).join(", ");
}

function mostrarModelos() {
  const itens = estado.modelos.map(modelo => {
    const card = botao("", () => {
      estado.modelo = modelo;
      mostrarModelos();
      atualizarSelecao();
      $("modelos").querySelector('[aria-pressed="true"]').focus({ preventScroll: true });
    }, "modelo");
    card.setAttribute("aria-pressed", estado.modelo === modelo);
    const miniatura = elemento("span", "miniatura");
    miniatura.setAttribute("aria-hidden", "true");
    for (let i = 0; i < 6; i++) miniatura.append(elemento("i"));
    card.append(miniatura, elemento("strong", "", modelo.nome),
      elemento("small", "resumo", resumoModelo(modelo)),
      elemento("small", "", arquivo(modelo.caminho)),
      elemento("small", "", tempoDeUso(modelo.ultimo_uso)));
    return card;
  });
  const adicionar = botao("", () => executar(async () => {
    const modelo = await api().adicionar_modelo();
    if (!modelo) return;
    estado.modelo = estado.modelos.find(item => item.caminho === modelo.caminho);
    if (!estado.modelo) {
      estado.modelos.push(modelo);
      estado.modelo = modelo;
    }
    mostrarModelos();
    atualizarSelecao();
  }, adicionar), "modelo adicionar");
  const mais = elemento("span", "", "+");
  mais.setAttribute("aria-hidden", "true");
  adicionar.append(mais, elemento("strong", "", "Adicionar modelo"));
  $("modelos").replaceChildren(...itens, adicionar);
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
      if (estado.modelo === modelo) estado.modelo = estado.modelos[0] || null;
      mostrarModelos();
      atualizarSelecao();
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
  processo: { icone: "⚖", descricao: "Página do processo: juízo, autos, chave, autor" },
  decisao: { icone: "§", descricao: "Decisão do eproc: classe, dispositivo, UC" },
  pdf: { icone: "▤", descricao: "PDF aberto no Chrome" },
  sgd: { icone: "✉", descricao: "SGD: números do ofício e do SGD" },
};
const abaUtil = aba => Boolean(tipoAba(aba));
const abasSelecionadas = () => estado.abas.filter(aba => estado.selecionadas.has(aba.id));

function mostrarAbas() {
  const itens = estado.abas.map(aba => {
    const tipo = TIPOS_ABA[tipoAba(aba)];
    const item = elemento("label", "aba");
    const selecionar = elemento("input");
    selecionar.type = "checkbox";
    selecionar.disabled = !tipo;
    selecionar.checked = estado.selecionadas.has(aba.id);
    selecionar.onchange = () => {
      if (selecionar.checked) estado.selecionadas.add(aba.id);
      else estado.selecionadas.delete(aba.id);
      atualizarSelecao();
    };
    const icone = elemento("span", "icone", tipo ? tipo.icone : "○");
    icone.setAttribute("aria-hidden", "true");
    const info = elemento("span");
    const titulo = aba.eh_processo ? aba.titulo + (aba.numero ? " · " + aba.numero : "") :
      aba.titulo + " (" + aba.dominio + ")";
    info.append(elemento("strong", "", titulo),
      elemento("small", "", tipo ? tipo.descricao : "Esta aba não tem dados do ofício"));
    item.append(icone, info, selecionar);
    return item;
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

function mostrarPDF() {
  const area = $("arquivo-pdf");
  area.replaceChildren();
  if (!estado.pdf) return;
  const pdf = estado.pdf;
  const unidades = pdf.tamanho >= 1048576 ? "MB" : "KB";
  const tamanho = pdf.tamanho / (unidades === "MB" ? 1048576 : 1024);
  const detalhe = tamanho.toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " " + unidades +
    " · " + pdf.paginas + (pdf.paginas === 1 ? " página" : " páginas") + " · " +
    (pdf.pesquisavel ? "texto pesquisável ✓" : "sem texto pesquisável");
  const cartao = elemento("div", "pdf-selecionado");
  const info = elemento("div");
  info.append(elemento("strong", "", pdf.nome), elemento("small", pdf.pesquisavel ? "" : "sem-texto", detalhe));
  const remover = botao("×", () => {
    estado.pdf = null;
    mostrarPDF();
    atualizarSelecao();
    $("importar").focus();
  });
  remover.setAttribute("aria-label", "Remover PDF selecionado");
  cartao.append(elemento("span", "pdf-icone", "PDF"), info, remover);
  area.append(elemento("h2", "", "Arquivo selecionado"), cartao);
}

function chipsSelecao(marcadas, pdf) {
  const fontes = [estado.modelo?.nome, ...marcadas.map(aba => TIPOS_ABA[tipoAba(aba)].icone + " " +
    (aba.eh_processo ? "Processo " + (aba.numero || aba.titulo) : aba.titulo))];
  if (pdf) fontes.push("PDF · " + pdf.nome);
  return fontes.filter(Boolean);
}

function atualizarSelecao() {
  const marcadas = abasSelecionadas();
  const grupos = [["chips-rodape", chipsSelecao(marcadas, estado.pdf)], ["chips-topo", estado.fontesLidas?.chips || []]];
  for (const [id, textos] of grupos) {
    $(id).replaceChildren(...textos.map(texto => {
      const chip = elemento("span", "chip", texto);
      chip.title = texto;
      return chip;
    }));
  }
  const pronto = marcadas.length || estado.pdf?.pesquisavel;
  $("ler").disabled = !estado.modelo || !pronto || estado.ocupado || $("importar").disabled;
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
  $("configuracoes").hidden = true;
  $("selecao").hidden = revisao;
  $("revisao").hidden = !revisao;
  for (const id of ["inicio", "chips-topo", "reler", "ler-outro-pdf"]) $(id).hidden = !revisao;
  $("config").hidden = false;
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

async function ler(releitura, outroPDF = false) {
  if (estado.ocupado) return;
  estado.ocupado = true;
  $("selecao").querySelector(".escolhas").inert = true;
  $("gerenciar").disabled = true;
  $("config").disabled = true;
  atualizarSelecao();
  $("ler-outro-pdf").disabled = $("reler").disabled = $("gerar").disabled = $("inicio").disabled = true;
  const controle = $(outroPDF ? "ler-outro-pdf" : releitura ? "reler" : "ler");
  const rotulo = controle.textContent;
  controle.textContent = outroPDF ? "Lendo PDF…" : "Lendo…";
  try {
    const atuais = releitura ? Object.fromEntries(Object.keys(estado.rotulos)
      .filter(campo => !cabecalho.includes(campo)).map(campo => [campo, estado.valores[campo] || ""])) : null;
    let fontes = estado.fontesLidas;
    if (!releitura) {
      const marcadas = abasSelecionadas();
      const pdf = estado.pdf?.pesquisavel ? estado.pdf : null;
      fontes = { abas: marcadas.map(aba => aba.id), usarPDF: Boolean(pdf), chips: chipsSelecao(marcadas, pdf) };
    }
    const resultado = outroPDF ? await api().ler_outro_pdf(atuais) :
      await api().ler(fontes.abas, fontes.usarPDF, atuais);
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
    const novos = preenchidos.filter(campo => outroPDF || estado.usados.includes(campo))
      .map(campo => estado.rotulos[campo]);
    const mensagem = outroPDF ? "Campos lidos do PDF: " : "Campos lidos: ";
    status(novos.length ? mensagem + novos.join(", ") + "." : "Nenhum campo novo preenchido.");
  } catch (erro) {
    status(erro.message || "Não foi possível ler o processo.", true);
  } finally {
    estado.ocupado = false;
    $("selecao").querySelector(".escolhas").inert = false;
    $("gerenciar").disabled = false;
    $("config").disabled = false;
    controle.textContent = rotulo;
    $("ler-outro-pdf").disabled = $("reler").disabled = $("gerar").disabled = $("inicio").disabled = false;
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
$("importar").onclick = async () => {
  const importacao = executar(async () => {
    const pdf = await api().importar_pdf();
    if (!pdf) return;
    estado.pdf = pdf;
    mostrarPDF();
  }, $("importar"));
  atualizarSelecao();
  await importacao;
  atualizarSelecao();
};
$("ler").onclick = () => ler(false);
$("reler").onclick = () => ler(true);
$("ler-outro-pdf").onclick = () => ler(true, true);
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
  $("inicio").disabled = $("reler").disabled = $("ler-outro-pdf").disabled = true;
  try {
    const valores = Object.fromEntries(estado.usados.map(campo => [campo, estado.valores[campo] || ""]));
    const resultado = await api().gerar(estado.modelo.caminho, valores, $("nome-arquivo").value);
    if (!resultado) return;
    Object.assign(estado.modelo, resultado.modelo);
    $("destino").textContent = [resultado.destino, resultado.aviso].filter(Boolean).join(" · ");
    $("dialogo-gerado").showModal();
  } finally {
    $("config").disabled = false;
    $("inicio").disabled = $("reler").disabled = $("ler-outro-pdf").disabled = false;
  }
}, $("gerar"));

ligarAcao("abrir-chrome", () => api().abrir_chrome());
async function mostrarPasta() {
  const pasta = await api().pasta_saida();
  $("caminho-pasta").textContent = pasta || "não definida";
}

$("config").onclick = () => executar(async () => {
  const revisao = !$("revisao").hidden;
  for (const id of ["selecao", "revisao", "inicio", "chips-topo", "reler", "ler-outro-pdf", "config"]) {
    $(id).hidden = true;
  }
  $("configuracoes").hidden = false;
  $("voltar-config").onclick = () => {
    mostrarRevisao(revisao);
    $("config").focus();
  };
  $("voltar-config").focus();
  await mostrarPasta();
}, $("config"));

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
  estado.modelo = estado.modelos[0] || null;
  estado.rotulos = inicio.rotulos;
  mostrarModelos();
  atualizarAvisoSGD();
  await atualizarAbas();
  if (inicio.aviso) status(inicio.aviso, true);
}), { once: true });
