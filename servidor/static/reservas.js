const linhasReservas = document.getElementById("linhas-reservas");
const linhasEstoque = document.getElementById("linhas-estoque");
const erroReservas = document.getElementById("erro-reservas");
const DURACAO = 180;

let reservas = [];

function linhaVazia(corpo, colunas, texto) {
  const linha = criarElemento("tr", "vazio");
  const celula = criarElemento("td", null, texto);
  celula.colSpan = colunas;
  linha.append(celula);
  corpo.replaceChildren(linha);
}

function formatarTempo(segundos) {
  const minutos = Math.floor(segundos / 60);
  return `${minutos}:${String(segundos % 60).padStart(2, "0")}`;
}

function celulaTempo(segundos) {
  const celula = criarElemento("td", "celula-tempo");
  const barra = criarElemento("span", "barra-tempo");
  const preenchimento = criarElemento("span", "barra-tempo-preenchida");
  preenchimento.style.width = `${Math.max(0, Math.min(100, (segundos / DURACAO) * 100))}%`;
  barra.classList.toggle("barra-tempo-final", segundos <= 30);
  barra.append(preenchimento);
  celula.append(criarElemento("span", "tempo-texto", formatarTempo(segundos)), barra);
  return celula;
}

function exibirReservas() {
  const ativas = reservas.filter((r) => r.tempo_restante > 0);
  document.getElementById("ind-reservas").textContent = ativas.length;
  document.getElementById("ind-unidades").textContent = ativas.reduce((soma, r) => soma + r.quantidade, 0);
  if (ativas.length === 0) return linhaVazia(linhasReservas, 6, "Nenhuma reserva ativa no momento.");
  linhasReservas.replaceChildren(
    ...ativas.map((r) => {
      const linha = document.createElement("tr");
      const usuario = criarElemento("td");
      usuario.append(criarElemento("span", "destaque", r.usuario), criarElemento("span", "subtexto", r.email));
      linha.append(
        criarElemento("td", "dados", r.id),
        usuario,
        criarElemento("td", null, `${r.produto} (Nº ${r.produto_id})`),
        criarElemento("td", "dados", r.quantidade),
        criarElemento("td", "dados", r.criada_em),
        celulaTempo(r.tempo_restante),
      );
      return linha;
    }),
  );
}

function exibirEstoque(produtos) {
  document.getElementById("ind-esgotados").textContent = produtos.filter((p) => p.disponivel === 0).length;
  if (produtos.length === 0) return linhaVazia(linhasEstoque, 5, "Nenhum produto cadastrado.");
  linhasEstoque.replaceChildren(
    ...produtos.map((p) => {
      const linha = document.createElement("tr");
      const disponivel = criarElemento("td");
      disponivel.append(criarElemento("span", p.disponivel === 0 ? "status status-falha" : "status status-ok", p.disponivel));
      linha.append(
        criarElemento("td", "dados", p.id),
        criarElemento("td", "destaque", p.nome),
        disponivel,
        criarElemento("td", "dados", p.reservado),
        criarElemento("td", "dados", p.disponivel + p.reservado),
      );
      return linha;
    }),
  );
}

async function atualizarReservas() {
  try {
    const resposta = await fetch("/reservas-ativas");
    const dados = await resposta.json();
    if (!resposta.ok) {
      erroReservas.hidden = false;
      erroReservas.textContent = dados.mensagem;
      return;
    }
    erroReservas.hidden = true;
    reservas = dados.reservas;
    exibirReservas();
    exibirEstoque(dados.produtos);
  } catch {
    // Painel fora do ar: tenta de novo no próximo ciclo.
  }
}

function contarUmSegundo() {
  for (const r of reservas) r.tempo_restante -= 1;
  exibirReservas();
}

atualizarReservas();
setInterval(atualizarReservas, 2000);
setInterval(contarUmSegundo, 1000);
