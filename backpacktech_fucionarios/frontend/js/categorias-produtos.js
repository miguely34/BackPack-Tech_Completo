// BACKPACK TECH — Categorias dinâmicas no formulário Produtos.
// Script adicional: não substitui produtos.js nem a integração de fornecedores.
(() => {
    const API_CATEGORIAS = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/categorias");
    const seletor = document.getElementById("categoria");
    if (!seletor) return;

    async function atualizarCategorias() {
        const selecionada = seletor.value;
        const resposta = await fetch(API_CATEGORIAS, {
            credentials: "include", cache: "no-store"
        });
        if (resposta.status === 401) {
            window.location.replace("login.html");
            return;
        }
        const dados = await resposta.json().catch(() => ({}));
        if (!resposta.ok) throw new Error(dados.erro || "Não foi possível consultar categorias.");
        const lista = dados.categorias || [];
        const opcoes = [new Option("Selecione uma categoria", "")];
        for (const categoria of lista) {
            opcoes.push(new Option(categoria.nome, String(categoria.id)));
            // A lista de produtos existente usa esse mapa para exibir nomes.
            if (typeof categorias !== "undefined") categorias[categoria.id] = categoria.nome;
        }
        seletor.replaceChildren(...opcoes);
        if (lista.some(item => String(item.id) === selecionada)) {
            seletor.value = selecionada;
        }
        if (typeof renderizarProdutos === "function" && Array.isArray(produtos)) {
            renderizarProdutos();
        }
    }

    function tentarAtualizar() {
        atualizarCategorias().catch(erro => {
            console.error("Erro ao carregar categorias:", erro);
            // Mantém o formulário existente utilizável em caso de falha temporária.
        });
    }
    // Atualiza nomes da tabela e as opções da seleção ao entrar na página.
    tentarAtualizar();
    // Atualiza novamente cada vez que o usuário abrir Novo ou Editar.
    document.addEventListener("click", evento => {
        if (evento.target.closest("#btnNovoProduto, .btn-editar")) {
            tentarAtualizar();
        }
    });
})();
