// BACKPACK TECH — ESTOQUE DIGITAL (SUPABASE)
const API_ESTOQUE = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/estoque");
const listaEstoque = document.getElementById("listaEstoque");
const modal = document.getElementById("modalEstoque");
const formulario = document.getElementById("formEstoque");
const pesquisa = document.getElementById("pesquisa");
const filtroStatus = document.getElementById("filtroStatus");
const botaoSalvar = formulario.querySelector('button[type="submit"]');
let estoque = [];
let produtoSelecionado = null;

function obterStatus(produto) {
    if (!produto.configurado) {
        return { nome: "Não configurado", classe: "nao-configurado", filtro: "esgotado" };
    }
    if (produto.quantidade === 0) {
        return { nome: "Esgotado", classe: "esgotado", filtro: "esgotado" };
    }
    if (produto.quantidade <= produto.minimo) {
        return { nome: "Estoque baixo", classe: "baixo", filtro: "baixo" };
    }
    return { nome: "Disponível", classe: "disponivel", filtro: "disponivel" };
}

function atualizarIndicadores() {
    document.getElementById("totalProdutos").textContent = estoque.length;
    document.getElementById("totalDisponivel").textContent = estoque.reduce(
        (soma, produto) => soma + produto.quantidade, 0
    ).toLocaleString("pt-BR");
    document.getElementById("totalBaixo").textContent = estoque.filter(
        produto => obterStatus(produto).filtro === "baixo"
    ).length;
    document.getElementById("totalEsgotado").textContent = estoque.filter(
        produto => obterStatus(produto).filtro === "esgotado"
    ).length;
}

function mensagemTabela(mensagem) {
    listaEstoque.replaceChildren();
    const linha = document.createElement("tr");
    const coluna = document.createElement("td");
    coluna.colSpan = 6;
    coluna.textContent = mensagem;
    linha.appendChild(coluna);
    listaEstoque.appendChild(linha);
}

function renderizarEstoque() {
    listaEstoque.replaceChildren();
    const termo = pesquisa.value.trim().toLocaleLowerCase("pt-BR");
    const filtro = filtroStatus.value;
    const encontrados = estoque.filter(produto => {
        const combinaNome = produto.nome.toLocaleLowerCase("pt-BR").includes(termo)
            || String(produto.id).includes(termo);
        const status = obterStatus(produto).filtro;
        return combinaNome && (filtro === "todos" || filtro === status);
    });

    if (!encontrados.length) mensagemTabela("Nenhum produto encontrado.");
    encontrados.forEach(produto => {
        const linha = document.createElement("tr");
        const valores = [produto.id, produto.nome, produto.quantidade, produto.minimo];
        for (const valor of valores) {
            const coluna = document.createElement("td");
            coluna.textContent = String(valor);
            linha.appendChild(coluna);
        }
        const status = obterStatus(produto);
        const colunaStatus = document.createElement("td");
        const etiqueta = document.createElement("span");
        etiqueta.className = `status ${status.classe}`;
        etiqueta.textContent = status.nome;
        colunaStatus.appendChild(etiqueta);
        linha.appendChild(colunaStatus);

        const colunaAcoes = document.createElement("td");
        const botao = document.createElement("button");
        botao.type = "button";
        botao.className = "btn-edit";
        botao.textContent = "Atualizar";
        botao.addEventListener("click", () => abrirModal(produto));
        colunaAcoes.appendChild(botao);
        linha.appendChild(colunaAcoes);
        listaEstoque.appendChild(linha);
    });
    document.getElementById("contadorEstoque").textContent =
        `${encontrados.length} produto(s) encontrado(s).`;
    atualizarIndicadores();
}

async function requisitar(url, opcoes = {}) {
    const resposta = await fetch(url, {
        credentials: "include", cache: "no-store", ...opcoes
    });
    if (resposta.status === 401) {
        window.location.replace("login.html");
        throw new Error("Sessão expirada. Faça login novamente.");
    }
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) throw new Error(dados.erro || "Não foi possível concluir a operação.");
    return dados;
}

async function carregarEstoque() {
    document.getElementById("contadorEstoque").textContent = "Carregando estoque...";
    mensagemTabela("Carregando estoque...");
    try {
        const dados = await requisitar(API_ESTOQUE);
        estoque = dados.estoque || [];
        renderizarEstoque();
    } catch (erro) {
        console.error("Erro ao carregar estoque:", erro);
        mensagemTabela(erro.message);
        document.getElementById("contadorEstoque").textContent = "Não foi possível carregar o estoque.";
    }
}

function abrirModal(produto) {
    produtoSelecionado = produto.id;
    document.getElementById("nomeProduto").textContent =
        `${produto.nome} (produto #${produto.id})`;
    document.getElementById("quantidade").value = produto.quantidade;
    document.getElementById("minimo").value = produto.minimo;
    modal.style.display = "flex";
}
function fecharModal() {
    modal.style.display = "none";
    formulario.reset();
    produtoSelecionado = null;
}
document.getElementById("fecharModal").addEventListener("click", fecharModal);
document.getElementById("cancelar").addEventListener("click", fecharModal);

formulario.addEventListener("submit", async evento => {
    evento.preventDefault();
    if (produtoSelecionado === null) return;
    const quantidade = Number(document.getElementById("quantidade").value);
    const minimo = Number(document.getElementById("minimo").value);
    if (!Number.isInteger(quantidade) || !Number.isInteger(minimo)
            || quantidade < 0 || minimo < 0
            || quantidade > 1000000 || minimo > 1000000) {
        BPTAvisos.exibir("Informe quantidades inteiras entre 0 e 1.000.000.", "atencao");
        return;
    }
    botaoSalvar.disabled = true;
    botaoSalvar.textContent = "Salvando...";
    try {
        const dados = await requisitar(`${API_ESTOQUE}/${produtoSelecionado}`, {
            method: "PUT", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ quantidade, minimo })
        });
        BPTAvisos.exibir(dados.mensagem || "Estoque atualizado!", "sucesso");
        fecharModal();
        await carregarEstoque();
    } catch (erro) {
        console.error("Erro ao atualizar estoque:", erro);
        BPTAvisos.exibir(erro.message, "erro");
    } finally {
        botaoSalvar.disabled = false;
        botaoSalvar.textContent = "Salvar alterações";
    }
});

pesquisa.addEventListener("input", renderizarEstoque);
filtroStatus.addEventListener("change", renderizarEstoque);
carregarEstoque();
