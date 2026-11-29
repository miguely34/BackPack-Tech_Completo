// BACKPACK TECH — FORNECEDORES REAIS (SUPABASE + HIERARQUIA)
const API_FORNECEDORES = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/fornecedores");

const listaFornecedores = document.getElementById("listaFornecedores");
const pesquisa = document.getElementById("pesquisa");
const contador = document.getElementById("contadorFornecedores");
const modal = document.getElementById("modalFornecedor");
const formulario = document.getElementById("formFornecedor");
const tituloModal = document.getElementById("tituloModal");
const botaoSalvar = formulario.querySelector('button[type="submit"]');
const botaoNovo = document.getElementById("btnNovoFornecedor");
const avisoPermissao = document.getElementById("avisoPermissao");
const perfilFornecedorLabel = document.getElementById("perfilFornecedorLabel");

let fornecedores = [];
let podeGerenciar = false;
let idEdicao = null;

function mensagemTabela(mensagem) {
    listaFornecedores.replaceChildren();
    const linha = document.createElement("tr");
    const coluna = document.createElement("td");
    coluna.colSpan = 7;
    coluna.textContent = mensagem;
    coluna.className = "celula-mensagem";
    linha.appendChild(coluna);
    listaFornecedores.appendChild(linha);
}

function renderizarFornecedores() {
    const filtro = pesquisa.value.trim().toLocaleLowerCase("pt-BR");
    const filtrados = fornecedores.filter(fornecedor =>
        fornecedor.nome.toLocaleLowerCase("pt-BR").includes(filtro) ||
        (fornecedor.email || "").toLocaleLowerCase("pt-BR").includes(filtro) ||
        (fornecedor.cnpj || "").includes(filtro) ||
        String(fornecedor.id).includes(filtro)
    );

    listaFornecedores.replaceChildren();
    if (!filtrados.length) mensagemTabela("Nenhum fornecedor encontrado.");

    filtrados.forEach(fornecedor => {
        const linha = document.createElement("tr");
        const valores = [
            `#${fornecedor.id}`, fornecedor.nome,
            fornecedor.cnpj || "—", fornecedor.email || "—",
            fornecedor.telefone || "—", String(fornecedor.produtos_vinculados ?? 0)
        ];

        valores.forEach(valor => {
            const coluna = document.createElement("td");
            coluna.textContent = valor;
            linha.appendChild(coluna);
        });

        const acoes = document.createElement("td");
        acoes.className = "acoes-fornecedor";
        if (podeGerenciar) {
            const editar = document.createElement("button");
            editar.type = "button";
            editar.textContent = "Editar";
            editar.className = "btn-edit";
            editar.dataset.acao = "editar";
            editar.dataset.id = fornecedor.id;

            const excluir = document.createElement("button");
            excluir.type = "button";
            excluir.textContent = "Excluir";
            excluir.className = "btn-delete";
            excluir.dataset.acao = "excluir";
            excluir.dataset.id = fornecedor.id;
            excluir.disabled = (fornecedor.produtos_vinculados ?? 0) > 0;
            if (excluir.disabled) {
                excluir.title = "Não pode excluir fornecedores com produtos vinculados.";
            }
            acoes.append(editar, excluir);
        } else {
            acoes.textContent = "Somente ADM";
        }
        linha.appendChild(acoes);
        listaFornecedores.appendChild(linha);
    });
    contador.textContent = `${filtrados.length} fornecedor(es) encontrado(s).`;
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

async function carregarFornecedores() {
    contador.textContent = "Carregando fornecedores...";
    mensagemTabela("Carregando...");
    try {
        const dados = await requisitar(API_FORNECEDORES);
        fornecedores = dados.fornecedores || [];
        podeGerenciar = dados.pode_gerenciar === true;
        botaoNovo.hidden = !podeGerenciar;
        avisoPermissao.hidden = podeGerenciar;
        if (perfilFornecedorLabel && dados.cargo_label) {
            perfilFornecedorLabel.textContent = dados.cargo_label;
        }
        renderizarFornecedores();
    } catch (erro) {
        console.error("Erro ao consultar fornecedores:", erro);
        contador.textContent = "Falha ao consultar fornecedores.";
        mensagemTabela(erro.message);
    }
}

function abrirModal(fornecedor = null) {
    if (!podeGerenciar) return;
    formulario.reset();
    idEdicao = fornecedor ? fornecedor.id : null;
    tituloModal.textContent = fornecedor ? "Editar fornecedor" : "Novo fornecedor";
    botaoSalvar.textContent = fornecedor ? "Salvar alterações" : "Salvar fornecedor";
    if (fornecedor) {
        document.getElementById("nome").value = fornecedor.nome;
        document.getElementById("cnpj").value = fornecedor.cnpj;
        document.getElementById("email").value = fornecedor.email;
        document.getElementById("telefone").value = fornecedor.telefone;
    }
    modal.style.display = "flex";
    document.getElementById("nome").focus();
}

function fecharModal() {
    modal.style.display = "none";
    formulario.reset();
    idEdicao = null;
}

botaoNovo.addEventListener("click", () => abrirModal());
document.getElementById("fecharModal").addEventListener("click", fecharModal);
document.getElementById("cancelar").addEventListener("click", fecharModal);
modal.addEventListener("click", event => { if (event.target === modal) fecharModal(); });
document.addEventListener("keydown", event => {
    if (event.key === "Escape" && modal.style.display === "flex") fecharModal();
});

formulario.addEventListener("submit", async event => {
    event.preventDefault();
    if (!podeGerenciar) return;

    const novoFornecedor = {
        nome: document.getElementById("nome").value.trim(),
        cnpj: document.getElementById("cnpj").value.trim(),
        email: document.getElementById("email").value.trim(),
        telefone: document.getElementById("telefone").value.trim()
    };
    if (!novoFornecedor.nome || !novoFornecedor.email) {
        BPTAvisos.exibir("Preencha o nome e o e-mail.", "atencao");
        return;
    }
    if (novoFornecedor.cnpj && novoFornecedor.cnpj.replace(/\D/g, "").length !== 14) {
        BPTAvisos.exibir("O CNPJ precisa ter 14 dígitos.", "atencao");
        return;
    }

    const editando = idEdicao !== null;
    const url = editando ? `${API_FORNECEDORES}/${idEdicao}` : API_FORNECEDORES;
    botaoSalvar.disabled = true;
    botaoSalvar.textContent = "Salvando...";
    try {
        const dados = await requisitar(url, {
            method: editando ? "PUT" : "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(novoFornecedor)
        });
        fecharModal();
        await carregarFornecedores();
        BPTAvisos.exibir(dados.mensagem || "Fornecedor salvo com sucesso!", "sucesso");
    } catch (erro) {
        console.error("Erro ao salvar fornecedor:", erro);
        BPTAvisos.exibir(erro.message, "erro");
    } finally {
        botaoSalvar.disabled = false;
        botaoSalvar.textContent = idEdicao !== null ? "Salvar alterações" : "Salvar fornecedor";
    }
});

listaFornecedores.addEventListener("click", async event => {
    const botao = event.target.closest("button[data-acao]");
    if (!podeGerenciar || !botao || botao.disabled) return;
    const id = Number(botao.dataset.id);
    const fornecedor = fornecedores.find(item => item.id === id);
    if (!fornecedor) return;
    if (botao.dataset.acao === "editar") {
        abrirModal(fornecedor);
        return;
    }
    if (botao.dataset.acao === "excluir") {
        if (!await BPTAvisos.confirmar(`Excluir o fornecedor "${fornecedor.nome}"? Essa ação é irreversível.`)) return;
        botao.disabled = true;
        botao.textContent = "Excluindo...";
        try {
            const dados = await requisitar(`${API_FORNECEDORES}/${id}`, { method: "DELETE" });
            await carregarFornecedores();
            BPTAvisos.exibir(dados.mensagem || "Fornecedor excluído!", "sucesso");
        } catch (erro) {
            console.error("Erro ao excluir fornecedor:", erro);
            BPTAvisos.exibir(erro.message, "erro");
            await carregarFornecedores();
        }
    }
});

pesquisa.addEventListener("input", renderizarFornecedores);
carregarFornecedores();