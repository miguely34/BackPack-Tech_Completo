// ========================================
// PEDIDOS REAIS — BACKPACK TECH (CASCATA + MONGODB)
// ========================================
const API_PEDIDOS = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/pedidos");
const PERMITIR_ALTERAR_STATUS = true;

const lista = document.getElementById("listaPedidos");
const pesquisa = document.getElementById("pesquisaPedido");
const filtro = document.getElementById("filtroStatus");
let pedidos = [];

const rotulosStatus = {
    PENDENTE: "Aguardando pagamento",
    PAGO: "Pago",
    CONCLUIDO: "Concluído",
    CANCELADO: "Cancelado"
};

function rotuloStatus(status) {
    return rotulosStatus[status] || status || "Não informado";
}

function formatarValor(valor) {
    return Number(valor).toLocaleString("pt-BR", {
        style: "currency", currency: "BRL"
    });
}

function formatarData(valor) {
    if (!valor) return "—";
    const data = new Date(valor);
    return Number.isNaN(data.getTime())
        ? "—"
        : data.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

function adicionarCelula(linha, texto) {
    const celula = document.createElement("td");
    celula.textContent = String(texto);
    linha.appendChild(celula);
    return celula;
}

function atualizarIndicadores() {
    const contagem = status => pedidos.filter(p => p.status === status).length;
    document.getElementById("totalPedidos").textContent = pedidos.length;
    document.getElementById("aguardandoPagamento").textContent = contagem("PENDENTE");
    document.getElementById("pagamentosAprovados").textContent =
        contagem("PAGO") + contagem("CONCLUIDO");
    document.getElementById("pedidosConcluidos").textContent = contagem("CONCLUIDO");
}

function mostrarPedidos() {
    const busca = pesquisa.value.trim().toLowerCase();
    const statusFiltrado = filtro.value;
    lista.innerHTML = "";

    const encontrados = pedidos.filter(pedido => {
        const atendePesquisa = String(pedido.id).includes(busca) ||
            pedido.cliente.toLowerCase().includes(busca);
        return atendePesquisa && (!statusFiltrado || pedido.status === statusFiltrado);
    });

    if (!encontrados.length) {
        const linha = document.createElement("tr");
        const celula = adicionarCelula(linha, "Nenhum pedido encontrado.");
        celula.colSpan = 7;
        celula.style.textAlign = "center";
        celula.style.color = "#aaa";
        lista.appendChild(linha);
        return;
    }

    encontrados.forEach(pedido => {
        const linha = document.createElement("tr");
        const quantidade = pedido.produtos.reduce((soma, item) => soma + Number(item.quantidade), 0);
        adicionarCelula(linha, `#${pedido.id}`);
        adicionarCelula(linha, pedido.cliente);
        adicionarCelula(linha, formatarData(pedido.data));
        adicionarCelula(linha, formatarValor(pedido.total));
        adicionarCelula(linha, String(quantidade));

        const colunaStatus = document.createElement("td");
        const etiqueta = document.createElement("span");
        const classes = {
            PENDENTE: "pendente", PAGO: "pago",
            CONCLUIDO: "concluido", CANCELADO: "cancelado"
        };
        etiqueta.className = `pedido-status pedido-status-${classes[pedido.status] || "outro"}`;
        etiqueta.textContent = rotuloStatus(pedido.status);
        colunaStatus.appendChild(etiqueta);
        linha.appendChild(colunaStatus);

        const acoes = document.createElement("td");
        const botao = document.createElement("button");
        botao.type = "button";
        botao.textContent = "Detalhes";
        botao.addEventListener("click", () => abrirDetalhes(pedido));
        acoes.appendChild(botao);
        linha.appendChild(acoes);
        lista.appendChild(linha);
    });
}

function abrirDetalhes(pedido) {
    document.getElementById("modalPedido")?.remove();

    const modal = document.createElement("div");
    modal.id = "modalPedido";
    modal.className = "modal-pedido-overlay";
    modal.innerHTML = `
        <div class="modal-pedido-conteudo" role="dialog" aria-modal="true" aria-labelledby="tituloPedidoModal">
            <div class="modal-pedido-titulo">
                <h2 id="tituloPedidoModal"></h2>
                <button class="fechar-pedido" type="button" aria-label="Fechar">×</button>
            </div>
            <div class="modal-pedido-info"></div>
            <div class="modal-pedido-itens">
                <h3>Itens comprados</h3>
                <ul></ul>
            </div>
            <div class="modal-pedido-edicao"></div>
            <div class="modal-pedido-acoes">
                <button type="button" class="modal-pedido-cancelar">Fechar</button>
            </div>
        </div>`;

    modal.querySelector("#tituloPedidoModal").textContent = `Pedido #${pedido.id}`;
    const areaInfo = modal.querySelector(".modal-pedido-info");
    const campos = [
        ["Cliente", pedido.cliente],
        ["Data", formatarData(pedido.data)],
        ["Total", formatarValor(pedido.total)],
        ["Situação", rotuloStatus(pedido.status)]
    ];
    campos.forEach(([nome, valor]) => {
        const p = document.createElement("p");
        const strong = document.createElement("strong");
        strong.textContent = `${nome}: `;
        p.appendChild(strong);
        p.appendChild(document.createTextNode(String(valor)));
        areaInfo.appendChild(p);
    });

    const listaItens = modal.querySelector(".modal-pedido-itens ul");
    if (!pedido.produtos.length) {
        const li = document.createElement("li");
        li.textContent = "Este pedido não possui itens registrados.";
        listaItens.appendChild(li);
    } else {
        pedido.produtos.forEach(item => {
            const li = document.createElement("li");
            li.textContent = `${item.nome} · ${item.quantidade}x ${formatarValor(item.preco_unitario)}`;
            listaItens.appendChild(li);
        });
    }

    // ETAPA 4.7 — evita que o fluxo normal provisione uma licença por produto do combo.
    if (pedido.id_combo) {
        const area=modal.querySelector('.modal-pedido-edicao');
        const link=document.createElement('a');link.href='combos.html';
        link.textContent=`Compra empresarial • Combo #${pedido.id_combo}. Acompanhar na aba Combos.`;
        area.appendChild(link);
    }
    if (PERMITIR_ALTERAR_STATUS && !pedido.id_combo) {
        const areaEdicao = modal.querySelector(".modal-pedido-edicao");
        const label = document.createElement("label");
        label.setAttribute("for", "novoStatusPedido");
        label.textContent = "Alterar situação do pedido:";
        const select = document.createElement("select");
        select.id = "novoStatusPedido";
        const opcoes = [
            ["PENDENTE", "Aguardando pagamento"],
            ["PAGO", "Pago (aprova pagamento e prepara licença em Entregas)"],
            ["CONCLUIDO", "Concluído (libera automaticamente as licenças ESD)"],
            ["CANCELADO", "Cancelado (revoga licenças e devolve estoque)"]
        ];
        if (!opcoes.some(([valor]) => valor === pedido.status)) {
            opcoes.unshift([pedido.status, rotuloStatus(pedido.status)]);
        }
        opcoes.forEach(([valor, titulo]) => {
            const option = document.createElement("option");
            option.value = valor;
            option.textContent = titulo;
            select.appendChild(option);
        });
        select.value = pedido.status;
        areaEdicao.appendChild(label);
        areaEdicao.appendChild(select);
        const nota = document.createElement("p");
        nota.className = "modal-pedido-nota";
        nota.textContent = "A alteração atualiza pagamento, entregas digitais ESD e estoque em transação única no Supabase, sincronizando automaticamente o MongoDB Atlas.";
        areaEdicao.appendChild(nota);

        const salvar = document.createElement("button");
        salvar.type = "button";
        salvar.textContent = "Salvar status";
        modal.querySelector(".modal-pedido-acoes").prepend(salvar);
        salvar.addEventListener("click", async () => {
            if (select.value === pedido.status) {
                modal.remove();
                return;
            }
            if (!await BPTAvisos.confirmar(`Alterar pedido #${pedido.id} para "${rotuloStatus(select.value)}"?`)) return;
            salvar.disabled = true;
            salvar.textContent = "Salvando...";
            try {
                const resposta = await fetch(`${API_PEDIDOS}/${pedido.id}/status`, {
                    method: "PATCH",
                    credentials: "include",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ status: select.value })
                });
                if (resposta.status === 401) {
                    window.location.replace("login.html");
                    return;
                }
                const dados = await resposta.json();
                if (!resposta.ok) throw new Error(dados.erro || "Falha ao alterar status.");
                modal.remove();
                await carregarPedidos();
                BPTAvisos.exibir(dados.mensagem || "Pedido atualizado com sucesso!", "sucesso");
            } catch (erro) {
                console.error("Erro ao atualizar pedido:", erro);
                BPTAvisos.exibir(erro.message, "erro");
            } finally {
                salvar.disabled = false;
                salvar.textContent = "Salvar status";
            }
        });
    }

    document.body.appendChild(modal);
    const fechar = () => modal.remove();
    modal.querySelector(".fechar-pedido").addEventListener("click", fechar);
    modal.querySelector(".modal-pedido-cancelar").addEventListener("click", fechar);
    modal.addEventListener("click", evento => {
        if (evento.target === modal) fechar();
    });
}

async function carregarPedidos() {
    lista.innerHTML = "<tr><td colspan='7'>Carregando pedidos...</td></tr>";
    try {
        const resposta = await fetch(API_PEDIDOS, {
            method: "GET", credentials: "include", cache: "no-store"
        });
        if (resposta.status === 401) {
            window.location.replace("login.html");
            return;
        }
        const dados = await resposta.json();
        if (!resposta.ok) throw new Error(dados.erro || "Erro ao consultar pedidos.");
        pedidos = Array.isArray(dados.pedidos) ? dados.pedidos : [];
        atualizarIndicadores();
        mostrarPedidos();
    } catch (erro) {
        console.error("Erro ao carregar pedidos:", erro);
        lista.innerHTML = "";
        const linha = document.createElement("tr");
        const celula = adicionarCelula(linha, `Não foi possível carregar os pedidos: ${erro.message}`);
        celula.colSpan = 7;
        lista.appendChild(linha);
    }
}

pesquisa.addEventListener("input", mostrarPedidos);
filtro.addEventListener("change", mostrarPedidos);
carregarPedidos();