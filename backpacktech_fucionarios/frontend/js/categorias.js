// ========================================
// BACKPACK TECH — CATEGORIAS DO SUPABASE
// ========================================
const API_CATEGORIAS = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/categorias");

const listaCategorias = document.getElementById("listaCategorias");
const modal = document.getElementById("modalCategoria");
const formulario = document.getElementById("formCategoria");
const pesquisa = document.getElementById("pesquisa");
const tituloModal = document.getElementById("tituloModal");
const contador = document.getElementById("contadorCategorias");
const botaoSalvar = formulario.querySelector('button[type="submit"]');

let categorias = [];
let idEdicao = null;

function mostrarMensagemTabela(mensagem) {
    listaCategorias.replaceChildren();
    const linha = document.createElement("tr");
    const celula = document.createElement("td");
    celula.colSpan = 5;
    celula.textContent = mensagem;
    celula.className = "celula-mensagem";
    linha.appendChild(celula);
    listaCategorias.appendChild(linha);
}

function renderizarCategorias() {
    const termo = pesquisa.value.trim().toLocaleLowerCase("pt-BR");
    const encontradas = categorias.filter(categoria =>
        categoria.nome.toLocaleLowerCase("pt-BR").includes(termo) ||
        String(categoria.id).includes(termo)
    );

    listaCategorias.replaceChildren();
    if (!encontradas.length) {
        mostrarMensagemTabela("Nenhuma categoria encontrada.");
    }

    encontradas.forEach(categoria => {
        const linha = document.createElement("tr");
        const valores = [
            `#${categoria.id}`,
            categoria.nome,
            categoria.descricao || "—",
            String(categoria.produtos_vinculados)
        ];

        valores.forEach(valor => {
            const celula = document.createElement("td");
            celula.textContent = valor;
            linha.appendChild(celula);
        });

        const acoes = document.createElement("td");
        acoes.className = "acoes-categoria";

        const editar = document.createElement("button");
        editar.type = "button";
        editar.textContent = "Editar";
        editar.className = "btn-edit";
        editar.dataset.acao = "editar";
        editar.dataset.id = categoria.id;

        const excluir = document.createElement("button");
        excluir.type = "button";
        excluir.textContent = "Excluir";
        excluir.className = "btn-delete";
        excluir.dataset.acao = "excluir";
        excluir.dataset.id = categoria.id;
        excluir.disabled = categoria.produtos_vinculados > 0;
        if (excluir.disabled) {
            excluir.title = "Não é possível excluir categorias que possuem produtos.";
        }

        acoes.append(editar, excluir);
        linha.appendChild(acoes);
        listaCategorias.appendChild(linha);
    });

    contador.textContent = `${encontradas.length} categoria(s) encontrada(s).`;
}

async function requisitar(url, opcoes = {}) {
    const resposta = await fetch(url, {
        credentials: "include",
        cache: "no-store",
        ...opcoes
    });

    if (resposta.status === 401) {
        window.location.replace("login.html");
        throw new Error("Faça login novamente.");
    }

    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) {
        throw new Error(dados.erro || "Não foi possível concluir a operação.");
    }
    return dados;
}

async function carregarCategorias() {
    contador.textContent = "Carregando categorias...";
    mostrarMensagemTabela("Carregando...");
    try {
        const dados = await requisitar(API_CATEGORIAS);
        categorias = dados.categorias || [];
        renderizarCategorias();
    } catch (erro) {
        console.error("Falha ao consultar categorias:", erro);
        contador.textContent = "Erro ao consultar categorias.";
        mostrarMensagemTabela(erro.message);
    }
}

function abrirModal(categoria = null) {
    formulario.reset();
    idEdicao = categoria ? categoria.id : null;
    tituloModal.textContent = categoria ? "Editar categoria" : "Nova categoria";
    botaoSalvar.textContent = categoria ? "Salvar alterações" : "Salvar categoria";

    if (categoria) {
        document.getElementById("nome").value = categoria.nome;
        document.getElementById("descricao").value = categoria.descricao;
    }
    modal.style.display = "flex";
    document.getElementById("nome").focus();
}

function fecharModal() {
    modal.style.display = "none";
    formulario.reset();
    idEdicao = null;
}

document.getElementById("btnNovaCategoria").addEventListener("click", () => abrirModal());
document.getElementById("fecharModal").addEventListener("click", fecharModal);
document.getElementById("cancelar").addEventListener("click", fecharModal);

modal.addEventListener("click", event => {
    if (event.target === modal) fecharModal();
});

document.addEventListener("keydown", event => {
    if (event.key === "Escape" && modal.style.display === "flex") fecharModal();
});

formulario.addEventListener("submit", async event => {
    event.preventDefault();

    const nome = document.getElementById("nome").value.trim();
    const descricao = document.getElementById("descricao").value.trim();
    if (!nome || nome.length > 80 || descricao.length > 250) {
        BPTAvisos.exibir("Confira o nome e a descrição da categoria.", "atencao");
        return;
    }

    const editando = idEdicao !== null;
    const url = editando ? `${API_CATEGORIAS}/${idEdicao}` : API_CATEGORIAS;
    botaoSalvar.disabled = true;
    botaoSalvar.textContent = "Salvando...";

    try {
        const dados = await requisitar(url, {
            method: editando ? "PUT" : "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({nome, descricao})
        });
        fecharModal();
        await carregarCategorias();
        BPTAvisos.exibir(dados.mensagem || "Categoria salva com sucesso!", "sucesso");
    } catch (erro) {
        console.error("Falha ao salvar categoria:", erro);
        BPTAvisos.exibir(erro.message, "erro");
    } finally {
        botaoSalvar.disabled = false;
        botaoSalvar.textContent = idEdicao !== null ? "Salvar alterações" : "Salvar categoria";
    }
});

listaCategorias.addEventListener("click", async event => {
    const botao = event.target.closest("button[data-acao]");
    if (!botao || botao.disabled) return;

    const id = Number(botao.dataset.id);
    const categoria = categorias.find(item => item.id === id);
    if (!categoria) return;

    if (botao.dataset.acao === "editar") {
        abrirModal(categoria);
        return;
    }

    if (botao.dataset.acao === "excluir") {
        if (!await BPTAvisos.confirmar(`Excluir a categoria "${categoria.nome}"? Essa ação não pode ser desfeita.`)) {
            return;
        }
        botao.disabled = true;
        botao.textContent = "Excluindo...";
        try {
            const dados = await requisitar(`${API_CATEGORIAS}/${id}`, {
                method: "DELETE"
            });
            await carregarCategorias();
            BPTAvisos.exibir(dados.mensagem || "Categoria excluída!", "sucesso");
        } catch (erro) {
            console.error("Falha ao excluir categoria:", erro);
            BPTAvisos.exibir(erro.message, "erro");
            await carregarCategorias();
        }
    }
});

pesquisa.addEventListener("input", renderizarCategorias);
carregarCategorias();
