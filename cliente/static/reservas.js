const listaReservas = document.getElementById("lista-reservas");
const dicaReservas = document.getElementById("dica-reservas");
const botaoAtualizarReservas = document.getElementById("botao-atualizar-reservas");
const reservaVazia = document.getElementById("reserva-vazia");
const reservaVer = document.getElementById("reserva-ver");
const dadosReserva = document.getElementById("dados-reserva");
const formQuantidade = document.getElementById("form-quantidade");
const dialogoCancelamento = document.getElementById("dialogo-cancelamento");
const botaoConfirmarCancelamento = document.getElementById("botao-confirmar-cancelamento");
const DURACAO_RESERVA = 180;

let reservas = [];
let selecionada = null;

const mesmoId = (a, b) => String(a) === String(b);
const caminhoDaReserva = (id) => `/orders/${encodeURIComponent(String(id))}`;

function comPrazo(reserva, recebidaEm = Date.now()) {
  const segundos = Number(reserva.tempoRestanteSegundos);
  return { ...reserva, prazoLocal: recebidaEm + (Number.isFinite(segundos) ? segundos : 0) * 1000 };
}

function segundosRestantes(reserva) {
  return Math.max(0, Math.ceil((reserva.prazoLocal - Date.now()) / 1000));
}

function formatarTempo(segundos) {
  return `${Math.floor(segundos / 60)}:${String(segundos % 60).padStart(2, "0")}`;
}

function porcentagem(segundos) {
  return `${Math.max(0, Math.min(100, (segundos / DURACAO_RESERVA) * 100))}%`;
}

function formatarInstante(texto) {
  const data = new Date(texto);
  return Number.isNaN(data.getTime()) ? texto ?? "—" : data.toLocaleString("pt-BR");
}

function bilheteDaReserva(reserva) {
  const item = criarElemento("li", "bilhete");
  item.dataset.id = reserva.id;
  if (selecionada && mesmoId(selecionada.id, reserva.id)) item.classList.add("bilhete-selecionado");

  const principal = criarElemento("div", "bilhete-principal");
  const barra = criarElemento("span", "barra-tempo");
  barra.append(criarElemento("span", "barra-tempo-preenchida"));
  principal.append(
    criarElemento("p", "bilhete-numero", `Reserva Nº ${reserva.id}`),
    criarElemento("p", "bilhete-nome", reserva.produto?.nome ?? `Produto ${reserva.produto?.id ?? "?"}`),
    criarElemento("p", "bilhete-descricao", `${reserva.quantidade} unidade(s) reservada(s)`),
    barra,
  );

  const canhoto = criarElemento("div", "bilhete-canhoto");
  const botao = criarElemento("button", "botao botao-pequeno botao-secundario", "Consultar");
  botao.type = "button";
  botao.setAttribute("aria-label", `Consultar reserva ${reserva.id}`);
  botao.addEventListener("click", () => comBotaoOcupado(botao, () => consultarReserva(reserva.id)));
  canhoto.append(criarElemento("p", "bilhete-quantidade tempo-bilhete", "0:00"), criarElemento("p", "bilhete-unidade", "restantes"), botao);
  item.append(principal, canhoto);
  return item;
}

function exibirLista() {
  listaReservas.replaceChildren(...reservas.map(bilheteDaReserva));
  dicaReservas.hidden = reservas.length > 0;
  if (reservas.length === 0) dicaReservas.textContent = "Você não tem reservas ativas neste servidor.";
  atualizarContagens();
}

function exibirSelecionada() {
  reservaVazia.hidden = Boolean(selecionada);
  reservaVer.hidden = !selecionada;
  document.getElementById("id-reserva").textContent = selecionada ? `Nº ${selecionada.id}` : "";
  if (!selecionada) return;
  dadosReserva.replaceChildren();
  const produto = selecionada.produto ?? {};
  for (const [rotulo, valor] of [
    ["Produto", `${produto.nome ?? "—"} (Nº ${produto.id ?? "?"})`],
    ["Descrição", produto.descricao || "Sem descrição."],
    ["Quantidade", selecionada.quantidade],
    ["Criada em", formatarInstante(selecionada.criadaEm)],
    ["Expira em", formatarInstante(selecionada.expiraEm)],
  ]) {
    dadosReserva.append(criarElemento("dt", null, rotulo), criarElemento("dd", null, valor ?? "—"));
  }
  formQuantidade.elements.quantidade.value = String(selecionada.quantidade ?? "");
  atualizarContagens();
}

function expirar(reserva) {
  reservas = reservas.filter((r) => !mesmoId(r.id, reserva.id));
  if (selecionada && mesmoId(selecionada.id, reserva.id)) {
    selecionada = null;
    exibirSelecionada();
  }
  exibirLista();
  mostrarMensagem(`A reserva Nº ${reserva.id} expirou e as unidades voltaram ao estoque.`, "erro");
}

function atualizarContagens() {
  for (const reserva of [...reservas]) {
    const segundos = segundosRestantes(reserva);
    if (segundos === 0) return expirar(reserva);
    const item = listaReservas.querySelector(`[data-id="${CSS.escape(String(reserva.id))}"]`);
    if (!item) continue;
    item.querySelector(".tempo-bilhete").textContent = formatarTempo(segundos);
    item.querySelector(".barra-tempo-preenchida").style.width = porcentagem(segundos);
    item.querySelector(".barra-tempo").classList.toggle("barra-tempo-final", segundos <= 30);
  }
  if (selecionada) {
    const segundos = segundosRestantes(selecionada);
    if (segundos === 0) return expirar(selecionada);
    document.getElementById("tempo-reserva").textContent = formatarTempo(segundos);
    document.getElementById("barra-reserva").style.width = porcentagem(segundos);
    document.querySelector(".barra-grande").classList.toggle("barra-tempo-final", segundos <= 30);
  }
}

function guardarReserva(reserva, recebidaEm) {
  const atualizada = comPrazo(reserva, recebidaEm);
  const existe = reservas.some((r) => mesmoId(r.id, atualizada.id));
  reservas = existe ? reservas.map((r) => (mesmoId(r.id, atualizada.id) ? atualizada : r)) : [...reservas, atualizada];
  reservas.sort((a, b) => Number(a.id) - Number(b.id));
  return atualizada;
}

async function carregarReservas(avisar) {
  const resposta = await enviarRequisicao("GET", "/orders", undefined, true);
  if (resposta.status === 401) return;
  if (!resposta.ok) {
    dicaReservas.textContent = "Não foi possível carregar suas reservas.";
    mostrarMensagem(resposta.mensagem, "erro");
    return;
  }
  if (!Array.isArray(resposta.corpo)) {
    dicaReservas.textContent = "O servidor respondeu à listagem em um formato inesperado.";
    mostrarMensagem(dicaReservas.textContent, "erro");
    return;
  }
  const agora = Date.now();
  reservas = resposta.corpo.map((r) => comPrazo(r, agora));
  if (selecionada) {
    const atual = reservas.find((r) => mesmoId(r.id, selecionada.id));
    selecionada = atual ?? null;
    exibirSelecionada();
  }
  exibirLista();
  if (avisar) mostrarMensagem("Lista de reservas atualizada.", "sucesso");
}

async function tratarFalha(resposta) {
  if (resposta.status === 401) return;
  mostrarMensagem(resposta.mensagem, "erro");
  if (resposta.status === 403) await carregarReservas(false);
}

async function consultarReserva(id) {
  const resposta = await enviarRequisicao("GET", caminhoDaReserva(id), undefined, true);
  if (!resposta.ok) return tratarFalha(resposta);
  selecionada = guardarReserva(resposta.corpo);
  exibirLista();
  exibirSelecionada();
  mostrarMensagem(`Reserva Nº ${selecionada.id} consultada no servidor.`, "sucesso");
}

async function alterarQuantidade(evento) {
  evento.preventDefault();
  const texto = lerCampos(formQuantidade, ["quantidade"]).quantidade;
  if (texto === String(selecionada.quantidade)) {
    mostrarMensagem("Nenhuma alteração para enviar.");
    return;
  }
  const resposta = await enviarRequisicao("PATCH", caminhoDaReserva(selecionada.id), { quantidade: converterNumero(texto) }, true);
  if (!resposta.ok) return tratarFalha(resposta);
  selecionada = guardarReserva(resposta.corpo);
  exibirLista();
  exibirSelecionada();
  mostrarMensagem(`Quantidade da reserva Nº ${selecionada.id} alterada para ${selecionada.quantidade}. O prazo continua o mesmo.`, "sucesso");
}

function pedirCancelamento() {
  document.getElementById("texto-cancelamento").textContent =
    `As ${selecionada.quantidade} unidade(s) de ${selecionada.produto?.nome ?? "produto"} voltam ao estoque na hora.`;
  dialogoCancelamento.showModal();
}

async function cancelarReserva() {
  const reserva = selecionada;
  const resposta = await enviarRequisicao("DELETE", caminhoDaReserva(reserva.id), undefined, true);
  dialogoCancelamento.close();
  if (!resposta.ok) return tratarFalha(resposta);
  reservas = reservas.filter((r) => !mesmoId(r.id, reserva.id));
  selecionada = null;
  exibirSelecionada();
  exibirLista();
  mostrarMensagem(`Reserva Nº ${reserva.id} cancelada.`, "sucesso");

  const produtoId = reserva.produto?.id;
  if (produtoId === undefined || produtoId === null) return;
  const estoque = await enviarRequisicao("GET", `/products/${encodeURIComponent(String(produtoId))}`, undefined, true);
  if (estoque.ok && estoque.corpo) {
    mostrarMensagem(`Reserva Nº ${reserva.id} cancelada. Estoque de ${estoque.corpo.nome ?? "produto"} atualizado: ${estoque.corpo.quantidade} unidade(s).`, "sucesso");
  }
}

function abrirReservaRecente() {
  const recente = lerArmazenado("reserva-recente");
  removerArmazenado("reserva-recente");
  if (!recente || recente.id === undefined) return;
  selecionada = guardarReserva(recente, recente.recebidaEm);
  exibirSelecionada();
}

botaoAtualizarReservas.addEventListener("click", () => comBotaoOcupado(botaoAtualizarReservas, () => carregarReservas(true)));
formQuantidade.addEventListener("submit", (e) => comBotaoOcupado(e.submitter ?? formQuantidade.querySelector("button"), () => alterarQuantidade(e)));
document.getElementById("botao-cancelar-reserva").addEventListener("click", pedirCancelamento);
document.getElementById("botao-manter-reserva").addEventListener("click", () => dialogoCancelamento.close());
botaoConfirmarCancelamento.addEventListener("click", () => comBotaoOcupado(botaoConfirmarCancelamento, cancelarReserva));

if (paginaLiberada) {
  abrirReservaRecente();
  carregarReservas(false);
  setInterval(atualizarContagens, 1000);
}
