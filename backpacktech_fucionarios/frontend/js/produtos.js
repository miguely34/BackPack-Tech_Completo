
const API_PRODUTOS = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/produtos");

const listaProdutos = document.getElementById("listaProdutos");
const pesquisa = document.getElementById("pesquisa");
const contador = document.getElementById("contadorProdutos");

const modal = document.getElementById("modalProduto");
const formulario = document.getElementById("formProduto");
const botaoSalvar = formulario.querySelector(".btn-save");
const tituloModal = document.getElementById("tituloModal");

const categorias = {
    1: "Sistemas Operacionais",
    2: "Segurança e Antivírus",
    3: "Produtividade e Office",
    4: "Design e Engenharia"
};

let produtos = [];
let produtoEmEdicao = null;

// BPT ETAPA 3 — upload opcional e prévia
const fotoInput = document.getElementById("fotoProduto");
const fotoPreview = document.getElementById("previewFotoProduto");
const fotoTexto = document.getElementById("textoFotoProduto");
const fotoRemover = document.getElementById("removerFotoProduto");
let fotoAlterada = false;
let fotoOriginal = "";
let fotoObjectURL = "";
function mostrarFotoProduto(url) {
    fotoPreview.hidden = !url;
    fotoTexto.hidden = !!url;
    fotoRemover.hidden = !url;
    if (url) fotoPreview.src = url; else fotoPreview.removeAttribute("src");
}
function limparFotoTemporaria() {
    if (fotoObjectURL) URL.revokeObjectURL(fotoObjectURL);
    fotoObjectURL = "";
}
function prepararFotoProduto(produto = null) {
    limparFotoTemporaria();
    fotoInput.value = "";
    fotoAlterada = false;
    fotoOriginal = produto?.tem_imagem ? `${API_PRODUTOS}/${Number(produto.id)}/imagem` : "";
    mostrarFotoProduto(fotoOriginal);
}
function avisoFoto(mensagem) {
    if (window.BPTAvisos) window.BPTAvisos.exibir(mensagem, "erro");
    else window.alert(mensagem);
}
fotoInput.addEventListener("change", () => {
    limparFotoTemporaria();
    const arquivo = fotoInput.files[0];
    if (!arquivo || !["image/jpeg", "image/png", "image/webp"].includes(arquivo.type) || arquivo.size > 5 * 1024 * 1024) {
        if (arquivo) avisoFoto("Selecione JPG, PNG ou WebP de até 5 MB.");
        fotoInput.value = "";
        fotoAlterada = false;
        mostrarFotoProduto(fotoOriginal);
        return;
    }
    fotoAlterada = true;
    fotoObjectURL = URL.createObjectURL(arquivo);
    mostrarFotoProduto(fotoObjectURL);
});
fotoRemover.addEventListener("click", () => {
    limparFotoTemporaria();
    fotoInput.value = "";
    fotoAlterada = true;
    mostrarFotoProduto("");
});
function lerFotoBase64(arquivo) {
    return new Promise((resolve, reject) => {
        const leitor = new FileReader();
        leitor.onload = () => resolve(String(leitor.result).split(",")[1]);
        leitor.onerror = () => reject(new Error("Não foi possível ler a foto."));
        leitor.readAsDataURL(arquivo);
    });
}


// ========================================
// FORMATAR PREÇO
// ========================================

function formatarPreco(valor) {
    return Number(valor).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL"
    });
}

// ========================================
// EXIBIR PRODUTOS
// ========================================

function renderizarProdutos() {
    const texto = pesquisa.value.toLowerCase().trim();

    const encontrados = produtos.filter(produto =>
        produto.nome.toLowerCase().includes(texto)
    );

    listaProdutos.innerHTML = "";

    if (encontrados.length === 0) {
        const linha = document.createElement("tr");
        const celula = document.createElement("td");

        celula.colSpan = 7;
        celula.textContent = "Nenhum produto encontrado.";

        linha.appendChild(celula);
        listaProdutos.appendChild(linha);
    }

    encontrados.forEach(produto => {
        const linha = document.createElement("tr");

        const valores = [
            produto.nome,
            categorias[produto.id_categoria] || "Outros",
            "—",
            formatarPreco(produto.preco),
            Number(produto.quantidade ?? 0)
        ];

        valores.forEach(valor => {
            const celula = document.createElement("td");
            celula.textContent = valor;
            linha.appendChild(celula);
        });

        // STATUS
        const celulaStatus = document.createElement("td");
        const status = document.createElement("span");

        status.className = produto.ativo
            ? "status disponivel"
            : "status esgotado";

        status.textContent = produto.ativo
            ? "Ativo"
            : "Inativo";

        celulaStatus.appendChild(status);
        linha.appendChild(celulaStatus);

        // BOTÃO EDITAR
        const celulaAcoes = document.createElement("td");
        const botaoEditar = document.createElement("button");

        botaoEditar.type = "button";
        botaoEditar.className = "btn-editar";
        botaoEditar.textContent = "Editar";

        botaoEditar.addEventListener("click", function () {
            abrirEdicao(produto);
        });

        celulaAcoes.appendChild(botaoEditar);

        // Botão de ativar/desativar
        const botaoStatus = document.createElement("button");

        botaoStatus.type = "button";
        botaoStatus.className = produto.ativo
            ? "btn-desativar"
            : "btn-reativar";

        botaoStatus.textContent = produto.ativo
            ? "Desativar"
            : "Reativar";

        botaoStatus.addEventListener("click", function () {
            alterarStatusProduto(produto, botaoStatus);
        });

        celulaAcoes.appendChild(botaoStatus);
        linha.appendChild(celulaAcoes);

        listaProdutos.appendChild(linha);
    });

    contador.textContent =
        `${encontrados.length} produto(s) encontrado(s).`;
}

// ========================================
// CONSULTAR PRODUTOS NO SUPABASE
// ========================================

async function carregarProdutos() {
    contador.textContent = "Carregando produtos...";

    try {
        const resposta = await fetch(API_PRODUTOS, {
            method: "GET",
            credentials: "include",
            cache: "no-store"
        });

        if (resposta.status === 401) {
            window.location.href = "login.html";
            return;
        }

        const dados = await resposta.json();

        if (!resposta.ok) {
            throw new Error(
                dados.erro || "Erro ao carregar produtos."
            );
        }

        produtos = dados.produtos || [];
        renderizarProdutos();

    } catch (erro) {
        console.error("Erro:", erro);
        contador.textContent =
            "Não foi possível carregar os produtos.";
    }
}

async function carregarFornecedores() {
    const resposta = await fetch(
        ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/fornecedores"),
        {
            credentials: "include",
            cache: "no-store"
        }
    );

    if (resposta.status === 401) {
        window.location.href = "login.html";
        throw new Error("Sua sessão expirou.");
    }

    const dados = await resposta.json();

    if (!resposta.ok) {
        throw new Error(
            dados.erro || "Erro ao carregar fornecedores."
        );
    }

    const select = document.getElementById("fornecedor");

    // Limpar a lista antiga
    select.innerHTML = "";

    // Opção inicial
    select.add(new Option("Selecione um fornecedor", ""));

    // Adicionar todos os fornecedores do Supabase
    dados.fornecedores.forEach(fornecedor => {
        select.add(
            new Option(fornecedor.nome, fornecedor.id)
        );
    });
}


// ========================================
// ABRIR CADASTRO DE NOVO PRODUTO
// ========================================

document.getElementById("btnNovoProduto")
    .addEventListener("click", async function () {
        try {
            await carregarFornecedores();

            produtoEmEdicao = null;
            formulario.reset();
            prepararFotoProduto();

            tituloModal.textContent = "Novo produto";
            botaoSalvar.textContent = "Salvar produto";

            modal.style.display = "flex";

        } catch (erro) {
            console.error(erro);
            BPTAvisos.exibir(erro.message, "erro");
        }
    });

// ========================================
// ABRIR EDIÇÃO DE PRODUTO
// ========================================

async function abrirEdicao(produto) {
    try {
        await carregarFornecedores();
    } catch (erro) {
        console.error(erro);
        BPTAvisos.exibir(erro.message, "erro");
        return;
    }
    produtoEmEdicao = produto.id;
    prepararFotoProduto(produto);

    tituloModal.textContent = "Editar produto";
    botaoSalvar.textContent = "Salvar alterações";

    document.getElementById("nome").value =
        produto.nome;

    document.getElementById("descricao").value =
        produto.descricao || "";

    document.getElementById("categoria").value =
        produto.id_categoria;

    document.getElementById("fornecedor").value =
        produto.id_fornecedor;

    document.getElementById("preco").value =
        produto.preco;

    modal.style.display = "flex";
}

// ========================================
// FECHAR MODAL
// ========================================

function fecharModal() {
    modal.style.display = "none";
    formulario.reset();
    prepararFotoProduto();
    produtoEmEdicao = null;
}

document.getElementById("fecharModal")
    .addEventListener("click", fecharModal);

document.getElementById("cancelar")
    .addEventListener("click", fecharModal);

// ========================================
// CADASTRAR OU EDITAR PRODUTO
// ========================================

formulario.addEventListener("submit", async function (event) {
    event.preventDefault();

    const dadosProduto = {
        nome: document.getElementById("nome").value.trim(),
        descricao: document.getElementById("descricao").value.trim(),
        id_categoria: Number(
            document.getElementById("categoria").value
        ),
        id_fornecedor: Number(
            document.getElementById("fornecedor").value
        ),
        preco: Number(
            document.getElementById("preco").value
        )
    };

    if (
        !dadosProduto.nome ||
        !dadosProduto.id_categoria ||
        !dadosProduto.id_fornecedor ||
        !Number.isFinite(dadosProduto.preco) ||
        dadosProduto.preco <= 0
    ) {
        BPTAvisos.exibir("Verifique os dados do produto.", "atencao");
        return;
    }

    const editando = produtoEmEdicao !== null;

    const url = editando
        ? `${API_PRODUTOS}/${produtoEmEdicao}`
        : API_PRODUTOS;

    const metodo = editando ? "PUT" : "POST";

    botaoSalvar.disabled = true;
    botaoSalvar.textContent = "Salvando...";

    try {
        if (fotoAlterada) {
            dadosProduto.imagem_base64 = fotoInput.files[0] ? await lerFotoBase64(fotoInput.files[0]) : null;
        }
        const resposta = await fetch(url, {
            method: metodo,
            credentials: "include",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(dadosProduto)
        });

        const dados = await resposta.json();

        if (resposta.status === 401) {
            BPTAvisos.proximaPagina("Sua sessão expirou.", "atencao");
            window.location.href = "login.html";
            return;
        }

        if (!resposta.ok) {
            throw new Error(
                dados.erro || "Erro ao salvar produto."
            );
        }

        BPTAvisos.exibir(editando
            ? "Produto atualizado com sucesso!"
            : "Produto cadastrado com sucesso!"
        , "sucesso");

        fecharModal();
        await carregarProdutos();

    } catch (erro) {
        console.error("Erro ao salvar:", erro);
        BPTAvisos.exibir(erro.message, "erro");

    } finally {
        botaoSalvar.disabled = false;
        botaoSalvar.textContent =
            produtoEmEdicao !== null
                ? "Salvar alterações"
                : "Salvar produto";
    }
});

// ========================================
// PESQUISA
// ========================================

pesquisa.addEventListener("input", renderizarProdutos);

// ========================================
// INICIALIZAÇÃO
// ========================================

carregarProdutos();

// ========================================
// ATIVAR E DESATIVAR PRODUTOS
// ========================================

async function alterarStatusProduto(produto, botao) {
    const novoStatus = !produto.ativo;

    const acao = novoStatus ? "reativar" : "desativar";

    if (!await BPTAvisos.confirmar(`Deseja ${acao} o produto "${produto.nome}"?`)) {
        return;
    }

    botao.disabled = true;
    botao.textContent = "Aguarde...";

    try {
        const resposta = await fetch(
            `${API_PRODUTOS}/${produto.id}/status`,
            {
                method: "PATCH",
                credentials: "include",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    ativo: novoStatus
                })
            }
        );

        const dados = await resposta.json();

        if (resposta.status === 401) {
            window.location.href = "login.html";
            return;
        }

        if (!resposta.ok) {
            throw new Error(
                dados.erro || "Não foi possível alterar o status."
            );
        }

        BPTAvisos.exibir(dados.mensagem, "sucesso");

        // Atualiza a tabela com os dados do Supabase
        await carregarProdutos();

    } catch (erro) {
        console.error("Erro ao alterar status:", erro);
        BPTAvisos.exibir(erro.message, "erro");

        botao.disabled = false;
        botao.textContent = produto.ativo
            ? "Desativar"
            : "Reativar";
    }
}
