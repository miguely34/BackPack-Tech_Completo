const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";

// ===== DADOS DO CARRINHO =====

function obterCarrinho() {
    return JSON.parse(localStorage.getItem("carrinho")) || [];
}

// ===== FORMATAR PREÇO =====

function formatarPreco(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL"
    });
}

function nomeMetodoPagamento(metodo) {
    const mapa = {
        PIX: "PIX",
        CARTAO: "Cartão de crédito",
        CARTAO_CREDITO: "Cartão de crédito",
        CARTAO_DEBITO: "Cartão de débito"
    };
    return mapa[String(metodo || "").toUpperCase()] || metodo;
}

// ===== PRÉ-PREENCHER DADOS DO CLIENTE LOGADO =====

async function carregarDadosClienteCheckout() {
    try {
        const resposta = await fetch(`${API_BASE}/api/minha-conta`, {
            method: "GET",
            credentials: "include",
            cache: "no-store"
        });
        if (!resposta.ok) return;

        const dados = await resposta.json();
        const cliente = dados.cliente;
        if (!cliente) return;

        if (cliente.nome) document.getElementById("nome").value = cliente.nome;
        if (cliente.email) document.getElementById("email").value = cliente.email;
        if (cliente.cpf) document.getElementById("cpf").value = cliente.cpf;
        if (cliente.telefone) document.getElementById("telefone").value = cliente.telefone;
    } catch (erro) {
        console.debug("Não foi possível pré-preencher dados do checkout:", erro);
    }
}

// ===== CARREGAR RESUMO DO PEDIDO =====

function carregarResumo() {
    const carrinho = obterCarrinho();

    const checkoutVazio = document.getElementById("checkout-vazio");
    const checkoutConteudo = document.getElementById("checkout-conteudo");
    const listaProdutos = document.getElementById("checkout-produtos");

    if (carrinho.length === 0) {
        checkoutVazio.hidden = false;
        checkoutConteudo.hidden = true;
        return;
    }

    checkoutVazio.hidden = true;
    checkoutConteudo.hidden = false;

    let total = 0;
    listaProdutos.innerHTML = "";

    carrinho.forEach(produto => {
        const subtotal = Number(produto.preco) * Number(produto.quantidade);
        total += subtotal;

        listaProdutos.innerHTML += `
            <div class="checkout-item">
                <img src="${produto.imagem}" alt="${produto.nome}">
                <div class="checkout-item-info">
                    <strong>${produto.nome}</strong>
                    <small>Quantidade: ${produto.quantidade}</small>
                </div>
                <span class="checkout-item-preco">
                    ${formatarPreco(subtotal)}
                </span>
            </div>
        `;
    });

    document.getElementById("checkout-total").textContent = formatarPreco(total);
}

// ===== ENVIAR PEDIDO PARA O BACKEND =====

async function enviarPedidoBackend(carrinho, metodoPagamento, confirmarAgora) {
    const resposta = await fetch(
        `${API_BASE}/api/finalizar-pedido`,
        {
            method: "POST",
            credentials: "include",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                produtos: carrinho,
                metodo_pagamento: metodoPagamento,
                confirmar_agora: confirmarAgora
            })
        }
    );

    const dados = await resposta.json().catch(() => ({}));

    if (resposta.status === 401) {
        BPTAvisos.proximaPagina("Faça login para finalizar a compra.", "atencao");
        window.location.href = "login.html";
        return null;
    }

    if (!resposta.ok) {
        throw new Error(dados.erro || "Não foi possível registrar o pedido.");
    }

    localStorage.removeItem("carrinho");
    return dados;
}

// ===== MODAL DE CONFIRMAÇÃO NA SEÇÃO DE PAGAMENTO =====

function abrirModalConfirmacaoPagamento(carrinho, metodoPagamento) {
    document.getElementById("modalConfirmacaoPagamento")?.remove();

    const total = carrinho.reduce(
        (soma, item) => soma + Number(item.preco) * Number(item.quantidade),
        0
    );
    const totalFormatado = formatarPreco(total);
    const rotuloMetodo = nomeMetodoPagamento(metodoPagamento);
    const codigoPix = `00020126580014BR.GOV.BCB.PIX0136backpacktech-pagamentos-20265204000053039865406${total.toFixed(2)}5802BR5913BACKPACK TECH6006RECIFE6304BPT9`;

    const overlay = document.createElement("div");
    overlay.id = "modalConfirmacaoPagamento";
    overlay.style.cssText = [
        "position: fixed", "inset: 0", "z-index: 999",
        "background: rgba(0, 0, 0, 0.78)", "display: flex",
        "align-items: center", "justify-content: center", "padding: 20px"
    ].join(";");

    const caixa = document.createElement("div");
    caixa.setAttribute("role", "dialog");
    caixa.setAttribute("aria-modal", "true");
    caixa.style.cssText = [
        "background: #191a1e", "border: 1px solid #303136", "border-radius: 12px",
        "width: 100%", "max-width: 520px", "max-height: 90vh", "overflow-y: auto",
        "padding: 28px", "color: #ffffff", "box-shadow: 0 20px 60px rgba(0,0,0,0.55)"
    ].join(";");

    const titulo = document.createElement("h2");
    titulo.textContent = "Confirmação de pagamento";
    titulo.style.cssText = "font-size: 22px; margin-bottom: 8px;";

    const subtitulo = document.createElement("p");
    subtitulo.textContent = "Revise os dados abaixo e confirme o pagamento para concluir seu pedido.";
    subtitulo.style.cssText = "color: #a1a1aa; font-size: 13px; margin-bottom: 20px; line-height: 1.5;";

    const resumoBox = document.createElement("div");
    resumoBox.style.cssText = [
        "background: #101114", "border: 1px solid #292a30", "border-radius: 8px",
        "padding: 16px", "margin-bottom: 18px", "font-size: 14px", "line-height: 1.7"
    ].join(";");

    const linhaMetodo = document.createElement("p");
    linhaMetodo.innerHTML = `<strong>Forma de pagamento:</strong> `;
    linhaMetodo.appendChild(document.createTextNode(rotuloMetodo));

    const linhaQtd = document.createElement("p");
    const totalUnidades = carrinho.reduce((s, i) => s + Number(i.quantidade), 0);
    linhaQtd.innerHTML = `<strong>Itens no pedido:</strong> `;
    linhaQtd.appendChild(document.createTextNode(`${totalUnidades} licença(s)`));

    const linhaTotal = document.createElement("p");
    linhaTotal.style.cssText = "margin-top: 6px; font-size: 16px; color: #60a5fa;";
    linhaTotal.innerHTML = `<strong>Total a pagar:</strong> `;
    linhaTotal.appendChild(document.createTextNode(totalFormatado));

    resumoBox.append(linhaMetodo, linhaQtd, linhaTotal);

    const blocoInstrucao = document.createElement("div");
    blocoInstrucao.style.cssText = [
        "background: #172138", "border: 1px solid #263f69", "border-radius: 8px",
        "padding: 14px", "margin-bottom: 20px", "font-size: 13px", "color: #dbeafe", "line-height: 1.5"
    ].join(";");

    if (String(metodoPagamento).toUpperCase() === "PIX") {
        const pPix = document.createElement("p");
        pPix.textContent = "Código PIX Copia e Cola gerado para este pedido:";
        pPix.style.marginBottom = "8px";

        const campoPix = document.createElement("input");
        campoPix.type = "text";
        campoPix.readOnly = true;
        campoPix.value = codigoPix;
        campoPix.style.cssText = [
            "width: 100%", "padding: 10px", "border-radius: 6px", "border: 1px solid #34496b",
            "background: #101114", "color: #93c5fd", "font-size: 12px", "margin-bottom: 8px"
        ].join(";");

        const btnCopiarPix = document.createElement("button");
        btnCopiarPix.type = "button";
        btnCopiarPix.textContent = "Copiar código PIX";
        btnCopiarPix.style.cssText = [
            "padding: 8px 12px", "background: #202b42", "color: #93c5fd",
            "border: 1px solid #34496b", "border-radius: 6px", "cursor: pointer", "font-size: 12px"
        ].join(";");
        btnCopiarPix.addEventListener("click", async () => {
            try {
                if (navigator.clipboard) await navigator.clipboard.writeText(codigoPix);
                btnCopiarPix.textContent = "Código PIX copiado!";
            } catch (_) {
                campoPix.select();
            }
        });

        blocoInstrucao.append(pPix, campoPix, btnCopiarPix);
    } else {
        const pCartao = document.createElement("p");
        pCartao.textContent = `Autorização imediata via ${rotuloMetodo}. Ao confirmar abaixo, o pagamento será aprovado e o pedido seguirá para liberação da licença digital.`;
        blocoInstrucao.appendChild(pCartao);
    }

    const avisoErro = document.createElement("p");
    avisoErro.style.cssText = "color: #fb7185; font-size: 13px; margin-bottom: 12px; display: none;";

    const acoes = document.createElement("div");
    acoes.style.cssText = "display: flex; flex-direction: column; gap: 10px;";

    const btnConfirmarAgora = document.createElement("button");
    btnConfirmarAgora.type = "button";
    btnConfirmarAgora.textContent = "Confirmar pagamento agora";
    btnConfirmarAgora.style.cssText = [
        "width: 100%", "padding: 14px", "background: #16a34a", "color: #ffffff",
        "border: none", "border-radius: 8px", "font-size: 15px", "font-weight: bold", "cursor: pointer"
    ].join(";");

    const btnPagarDepois = document.createElement("button");
    btnPagarDepois.type = "button";
    btnPagarDepois.textContent = "Registrar como pendente (confirmar depois)";
    btnPagarDepois.style.cssText = [
        "width: 100%", "padding: 12px", "background: #202b42", "color: #93c5fd",
        "border: 1px solid #34496b", "border-radius: 8px", "font-size: 14px", "font-weight: 600", "cursor: pointer"
    ].join(";");

    const btnVoltar = document.createElement("button");
    btnVoltar.type = "button";
    btnVoltar.textContent = "Voltar e revisar";
    btnVoltar.style.cssText = [
        "width: 100%", "padding: 11px", "background: #303136", "color: #e4e4e7",
        "border: none", "border-radius: 8px", "font-size: 13px", "cursor: pointer"
    ].join(";");

    function travarBotoes(travar, textoPrincipal) {
        btnConfirmarAgora.disabled = travar;
        btnPagarDepois.disabled = travar;
        btnVoltar.disabled = travar;
        if (textoPrincipal) btnConfirmarAgora.textContent = textoPrincipal;
    }

    function mostrarSucessoNoModal(dados, confirmado) {
        caixa.innerHTML = "";

        const h2 = document.createElement("h2");
        h2.textContent = confirmado
            ? `Pagamento confirmado! Pedido #${dados.id_pedido}`
            : `Pedido #${dados.id_pedido} registrado como pendente`;
        h2.style.cssText = `font-size: 21px; margin-bottom: 12px; color: ${confirmado ? "#4ade80" : "#fbbf24"};`;

        const desc = document.createElement("p");
        desc.style.cssText = "color: #d4d4d8; font-size: 14px; line-height: 1.6; margin-bottom: 18px;";
        desc.textContent = confirmado
            ? `Seu pagamento via ${nomeMetodoPagamento(dados.metodo_pagamento)} no valor de ${formatarPreco(dados.total)} foi aprovado! Seu pedido já está marcado como PAGO e aguardando a liberação da chave digital pela equipe.`
            : `Seu pedido no valor de ${formatarPreco(dados.total)} foi reservado com sucesso. Você pode confirmar o pagamento quando quiser na aba "Histórico de compras" em Minha Conta.`;

        const btnIrPedidos = document.createElement("button");
        btnIrPedidos.type = "button";
        btnIrPedidos.textContent = "Ver no Histórico de Compras";
        btnIrPedidos.style.cssText = [
            "width: 100%", "padding: 14px", "background: #0866ff", "color: #ffffff",
            "border: none", "border-radius: 8px", "font-size: 15px", "font-weight: bold", "cursor: pointer"
        ].join(";");
        btnIrPedidos.addEventListener("click", () => {
            window.location.href = "minha-conta.html#pedidos";
        });

        caixa.append(h2, desc, btnIrPedidos);
    }

    btnConfirmarAgora.addEventListener("click", async () => {
        avisoErro.style.display = "none";
        travarBotoes(true, "Confirmando pagamento...");
        try {
            const dados = await enviarPedidoBackend(carrinho, metodoPagamento, true);
            if (dados) mostrarSucessoNoModal(dados, true);
        } catch (erro) {
            console.error("Erro ao confirmar pagamento:", erro);
            avisoErro.textContent = erro.message;
            avisoErro.style.display = "block";
            travarBotoes(false, "Confirmar pagamento agora");
        }
    });

    btnPagarDepois.addEventListener("click", async () => {
        avisoErro.style.display = "none";
        travarBotoes(true, "Confirmar pagamento agora");
        btnPagarDepois.textContent = "Registrando pedido...";
        try {
            const dados = await enviarPedidoBackend(carrinho, metodoPagamento, false);
            if (dados) mostrarSucessoNoModal(dados, false);
        } catch (erro) {
            console.error("Erro ao registrar pedido pendente:", erro);
            avisoErro.textContent = erro.message;
            avisoErro.style.display = "block";
            btnPagarDepois.textContent = "Registrar como pendente (confirmar depois)";
            travarBotoes(false, "Confirmar pagamento agora");
        }
    });

    btnVoltar.addEventListener("click", () => overlay.remove());
    overlay.addEventListener("click", e => {
        if (e.target === overlay && !btnConfirmarAgora.disabled) overlay.remove();
    });

    acoes.append(btnConfirmarAgora, btnPagarDepois, btnVoltar);
    caixa.append(titulo, subtitulo, resumoBox, blocoInstrucao, avisoErro, acoes);
    overlay.appendChild(caixa);
    document.body.appendChild(overlay);
}

// ===== SUBMISSÃO DO FORMULÁRIO DE CHECKOUT =====

document.getElementById("form-checkout")
    .addEventListener("submit", function (event) {
        event.preventDefault();

        const carrinho = obterCarrinho();
        if (carrinho.length === 0) {
            BPTAvisos.exibir("Seu carrinho está vazio!", "atencao");
            return;
        }

        const nome = document.getElementById("nome").value.trim();
        const email = document.getElementById("email").value.trim();
        const cpf = document.getElementById("cpf").value.trim();
        const telefone = document.getElementById("telefone").value.trim();
        const pagamento = document.querySelector('input[name="pagamento"]:checked');

        if (!nome || !email || !cpf || !telefone || !pagamento) {
            BPTAvisos.exibir("Preencha todos os campos e escolha a forma de pagamento!", "atencao");
            return;
        }

        abrirModalConfirmacaoPagamento(carrinho, pagamento.value);
    });

carregarResumo();
carregarDadosClienteCheckout();