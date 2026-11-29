
function carregarCarrinho() {
    const carrinho = JSON.parse(localStorage.getItem("carrinho")) || [];
    const lista = document.getElementById("lista-carrinho");

    lista.innerHTML = "";

    if (carrinho.length === 0) {
        lista.innerHTML = `
            <div class="carrinho-vazio">
                <h2>Seu carrinho está vazio</h2>
                <p>Explore nossos produtos e encontre o que precisa!</p>
                <a href="produtos.html">Ver produtos</a>
            </div>
        `;

        atualizarResumo(0);
        return;
    }

    let subtotal = 0;

    carrinho.forEach((produto, index) => {
        subtotal += produto.preco * produto.quantidade;

        lista.innerHTML += `
            <div class="produto-carrinho">

                <img src="${produto.imagem}" alt="${produto.nome}">

                <div class="produto-info">
                    <h3>${produto.nome}</h3>

                    <p>${produto.preco.toLocaleString("pt-BR", {
                        style: "currency",
                        currency: "BRL"
                    })}</p>

                    <div class="controle-quantidade">
                        <button onclick="alterarQuantidade(${index}, -1)">−</button>

                        <span>${produto.quantidade}</span>

                        <button onclick="alterarQuantidade(${index}, 1)">+</button>
                    </div>

                    <button class="remover-produto"
                        onclick="removerProduto(${index})">
                        Remover
                    </button>
                </div>

            </div>
        `;
    });

    atualizarResumo(subtotal);
}

function atualizarResumo(subtotal) {
    const valor = subtotal.toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL"
    });

    document.getElementById("subtotal").textContent = valor;
    document.getElementById("total").textContent = valor;
}

function alterarQuantidade(index, valor) {
    let carrinho = JSON.parse(localStorage.getItem("carrinho")) || [];

    if (!carrinho[index]) return;

    const novaQuantidade = carrinho[index].quantidade + valor;

    if (novaQuantidade > 10) {
        BPTAvisos.exibir("Máximo de 10 unidades por produto.", "atencao");
        return;
    }

    carrinho[index].quantidade = novaQuantidade;

    if (carrinho[index].quantidade <= 0) {
        carrinho.splice(index, 1);
    }

    localStorage.setItem("carrinho", JSON.stringify(carrinho));

    carregarCarrinho();
}

function removerProduto(index) {
    let carrinho = JSON.parse(localStorage.getItem("carrinho")) || [];

    carrinho.splice(index, 1);

    localStorage.setItem("carrinho", JSON.stringify(carrinho));

    carregarCarrinho();
}

document.getElementById("btn-finalizar").addEventListener("click", function() {

    const carrinho = JSON.parse(localStorage.getItem("carrinho")) || [];

    if (carrinho.length === 0) {
        BPTAvisos.exibir("Seu carrinho está vazio!", "atencao");
        return;
    }

    window.location.href = "checkout.html";

});

carregarCarrinho();