// ============================================================================
// BACKPACK TECH — FUNCIONÁRIOS REAIS NO SUPABASE (public.acesso_admin + HIERARQUIA)
// ============================================================================
const API_FUNCIONARIOS = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/funcionarios");

const listaFuncionarios = document.getElementById("listaFuncionarios");
const modal = document.getElementById("modalFuncionario");
const formulario = document.getElementById("formFuncionario");
const pesquisa = document.getElementById("pesquisa");
const filtroCargo = document.getElementById("filtroCargo");
const filtroStatus = document.getElementById("filtroStatus");
const tituloModal = document.getElementById("tituloModal");
const contador = document.getElementById("contadorFuncionarios");
const subtituloHierarquia = document.getElementById("subtituloHierarquia");
const selectCargo = document.getElementById("cargo");
const campoSenha = document.getElementById("senha");
const labelSenha = document.getElementById("labelSenha");
const campoLogin = document.getElementById("loginUsuario");
const campoEmail = document.getElementById("email");
const campoStatus = document.getElementById("status");
const botaoSalvar = document.getElementById("btnSalvarFuncionario");

let funcionarios = [];
let cargosGerenciaveis = [];
let idEdicao = null;

function formatarTelefone(valor) {
    const digitos = String(valor || "").replace(/\D/g, "");
    if (digitos.length === 11) {
        return digitos.replace(/^(\d{2})(\d{5})(\d{4})$/, "($1) $2-$3");
    }
    if (digitos.length === 10) {
        return digitos.replace(/^(\d{2})(\d{4})(\d{4})$/, "($1) $2-$3");
    }
    return valor || "—";
}

function popularSelectCargos() {
    selectCargo.replaceChildren();
    selectCargo.add(new Option("Selecione o cargo", ""));
    cargosGerenciaveis.forEach(item => {
        selectCargo.add(new Option(item.label, item.valor));
    });
}

function atualizarIndicadores() {
    document.getElementById("totalFuncionarios").textContent = funcionarios.length;
    document.getElementById("totalAtivos").textContent =
        funcionarios.filter(f => f.ativo).length;
    document.getElementById("totalInativos").textContent =
        funcionarios.filter(f => !f.ativo).length;
    document.getElementById("totalAtendentes").textContent =
        funcionarios.filter(f => f.cargo === "ATENDENTE").length;
}

function mostrarMensagemTabela(texto) {
    listaFuncionarios.replaceChildren();
    const linha = document.createElement("tr");
    const coluna = document.createElement("td");
    coluna.colSpan = 7;
    coluna.style.textAlign = "center";
    coluna.style.color = "#aaa";
    coluna.textContent = texto;
    linha.appendChild(coluna);
    listaFuncionarios.appendChild(linha);
}

function mostrarFuncionarios() {
    listaFuncionarios.replaceChildren();
    atualizarIndicadores();

    const termo = pesquisa.value.toLowerCase().trim();
    const cargoFiltrado = filtroCargo.value;
    const statusFiltrado = filtroStatus.value;

    const encontrados = funcionarios.filter(f => {
        const combinaPesquisa =
            f.nome.toLowerCase().includes(termo) ||
            f.email.toLowerCase().includes(termo) ||
            (f.login_usuario || "").toLowerCase().includes(termo) ||
            f.cargo_label.toLowerCase().includes(termo);

        const combinaCargo = !cargoFiltrado || f.cargo === cargoFiltrado;
        const statusTexto = f.ativo ? "Ativo" : "Inativo";
        const combinaStatus = !statusFiltrado || statusTexto === statusFiltrado;

        return combinaPesquisa && combinaCargo && combinaStatus;
    });

    contador.textContent = `${encontrados.length} colaborador(es) encontrado(s).`;

    if (encontrados.length === 0) {
        mostrarMensagemTabela("Nenhum funcionário encontrado.");
        return;
    }

    encontrados.forEach(f => {
        const linha = document.createElement("tr");

        const tdId = document.createElement("td");
        tdId.textContent = `#${f.id}`;
        linha.appendChild(tdId);

        const tdNome = document.createElement("td");
        tdNome.textContent = f.eh_proprio
            ? `${f.nome} (@${f.login_usuario}) — Você`
            : `${f.nome} (@${f.login_usuario})`;
        linha.appendChild(tdNome);

        const tdCargo = document.createElement("td");
        tdCargo.textContent = f.cargo_label;
        linha.appendChild(tdCargo);

        const tdEmail = document.createElement("td");
        tdEmail.textContent = f.email;
        linha.appendChild(tdEmail);

        const tdTel = document.createElement("td");
        tdTel.textContent = formatarTelefone(f.telefone);
        linha.appendChild(tdTel);

        const tdStatus = document.createElement("td");
        const etiqueta = document.createElement("span");
        etiqueta.className = "status " + (f.ativo ? "ativo" : "inativo");
        etiqueta.textContent = f.ativo ? "Ativo" : "Inativo";
        tdStatus.appendChild(etiqueta);
        linha.appendChild(tdStatus);

        const tdAcoes = document.createElement("td");
        if (f.pode_editar || f.pode_excluir) {
            if (f.pode_editar) {
                const botaoEditar = document.createElement("button");
                botaoEditar.type = "button";
                botaoEditar.className = "btn-edit";
                botaoEditar.textContent = "Editar";
                botaoEditar.dataset.action = "editar";
                botaoEditar.dataset.id = f.id;
                tdAcoes.appendChild(botaoEditar);
            }

            if (f.pode_excluir) {
                const botaoExcluir = document.createElement("button");
                botaoExcluir.type = "button";
                botaoExcluir.className = "btn-delete";
                botaoExcluir.textContent = "Excluir";
                botaoExcluir.dataset.action = "excluir";
                botaoExcluir.dataset.id = f.id;
                tdAcoes.appendChild(botaoExcluir);
            }
        } else {
            tdAcoes.style.color = "#888";
            tdAcoes.textContent = "Patente superior/igual";
        }
        linha.appendChild(tdAcoes);

        listaFuncionarios.appendChild(linha);
    });
}

async function requisitar(url, opcoes = {}) {
    const resposta = await fetch(url, {
        credentials: "include",
        cache: "no-store",
        ...opcoes
    });

    if (resposta.status === 401) {
        window.location.replace("login.html");
        throw new Error("Sessão expirada. Faça login novamente.");
    }

    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) {
        throw new Error(dados.erro || "Não foi possível concluir a operação.");
    }
    return dados;
}

async function carregarFuncionarios() {
    contador.textContent = "Carregando equipe...";
    mostrarMensagemTabela("Carregando funcionários do Supabase...");

    try {
        const dados = await requisitar(API_FUNCIONARIOS);
        funcionarios = dados.funcionarios || [];
        cargosGerenciaveis = dados.cargos_gerenciaveis || [];

        popularSelectCargos();

        if (dados.cargo_atual === "ADMINISTRADOR") {
            subtituloHierarquia.textContent =
                "Nível Administrador: você pode cadastrar e gerenciar todos os cargos (Administrador, Gerente, Funcionário e Atendente).";
        } else {
            subtituloHierarquia.textContent =
                "Nível Gerente: você pode cadastrar e gerenciar somente cargos abaixo da sua patente (Funcionário e Atendente).";
        }

        mostrarFuncionarios();
    } catch (erro) {
        console.error("Erro ao carregar funcionários:", erro);
        contador.textContent = "Falha ao carregar funcionários.";
        mostrarMensagemTabela(erro.message);
    }
}

function abrirModalCadastro() {
    idEdicao = null;
    formulario.reset();
    popularSelectCargos();

    tituloModal.textContent = "Novo funcionário";
    botaoSalvar.textContent = "Salvar funcionário";
    labelSenha.textContent = "Senha inicial (mínimo 6 caracteres)";
    campoSenha.required = true;
    campoSenha.placeholder = "Digite a senha inicial";
    selectCargo.disabled = false;
    campoStatus.disabled = false;

    modal.style.display = "flex";
    document.getElementById("nome").focus();
}

function abrirModalEdicao(funcionario) {
    idEdicao = funcionario.id;
    formulario.reset();
    popularSelectCargos();

    tituloModal.textContent = `Editar funcionário #${funcionario.id}`;
    botaoSalvar.textContent = "Salvar alterações";
    labelSenha.textContent = "Nova senha (opcional — deixe vazio para manter)";
    campoSenha.required = false;
    campoSenha.placeholder = "Deixe em branco para manter a senha atual";

    document.getElementById("nome").value = funcionario.nome;
    campoLogin.value = funcionario.login_usuario || "";
    selectCargo.value = funcionario.cargo;
    campoEmail.value = funcionario.email;
    document.getElementById("telefone").value = formatarTelefone(funcionario.telefone).replace("—", "");
    campoStatus.value = funcionario.ativo ? "Ativo" : "Inativo";

    // Impede o usuário logado de alterar o próprio cargo ou se auto-desativar
    selectCargo.disabled = Boolean(funcionario.eh_proprio);
    campoStatus.disabled = Boolean(funcionario.eh_proprio);

    modal.style.display = "flex";
    document.getElementById("nome").focus();
}

function fecharModal() {
    modal.style.display = "none";
    formulario.reset();
    idEdicao = null;
    selectCargo.disabled = false;
    campoStatus.disabled = false;
}

// Sugere automaticamente um login limpo ao digitar o e-mail num novo cadastro
campoEmail.addEventListener("blur", function () {
    if (idEdicao === null && !campoLogin.value.trim() && campoEmail.value.includes("@")) {
        campoLogin.value = campoEmail.value
            .split("@")[0]
            .toLowerCase()
            .replace(/[^a-z0-9._-]/g, "");
    }
});

document.getElementById("btnNovoFuncionario").addEventListener("click", abrirModalCadastro);
document.getElementById("fecharModal").addEventListener("click", fecharModal);
document.getElementById("cancelar").addEventListener("click", fecharModal);

modal.addEventListener("click", function (event) {
    if (event.target === modal) fecharModal();
});

document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && modal.style.display === "flex") fecharModal();
});

formulario.addEventListener("submit", async function (event) {
    event.preventDefault();

    const payload = {
        nome: document.getElementById("nome").value.trim(),
        login_usuario: campoLogin.value.trim().toLowerCase(),
        cargo: selectCargo.value,
        email: campoEmail.value.trim().toLowerCase(),
        telefone: document.getElementById("telefone").value.trim(),
        senha: campoSenha.value,
        ativo: campoStatus.value === "Ativo"
    };

    if (!payload.nome || !payload.login_usuario || !payload.cargo || !payload.email) {
        BPTAvisos.exibir("Preencha nome, login, cargo e e-mail.", "atencao");
        return;
    }

    if (idEdicao === null && payload.senha.length < 6) {
        BPTAvisos.exibir("Informe uma senha inicial com pelo menos 6 caracteres.", "atencao");
        return;
    }

    if (idEdicao !== null && payload.senha && payload.senha.length < 6) {
        BPTAvisos.exibir("A nova senha precisa ter pelo menos 6 caracteres.", "atencao");
        return;
    }

    const editando = idEdicao !== null;
    const url = editando ? `${API_FUNCIONARIOS}/${idEdicao}` : API_FUNCIONARIOS;

    botaoSalvar.disabled = true;
    botaoSalvar.textContent = "Salvando...";

    try {
        const dados = await requisitar(url, {
            method: editando ? "PUT" : "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });

        fecharModal();
        await carregarFuncionarios();
        BPTAvisos.exibir(dados.mensagem || "Funcionário salvo com sucesso!", "sucesso");
    } catch (erro) {
        console.error("Erro ao salvar funcionário:", erro);
        BPTAvisos.exibir(erro.message, "erro");
    } finally {
        botaoSalvar.disabled = false;
        botaoSalvar.textContent = editando ? "Salvar alterações" : "Salvar funcionário";
    }
});

listaFuncionarios.addEventListener("click", async function (event) {
    const botao = event.target.closest("button[data-action]");
    if (!botao) return;

    const id = Number(botao.dataset.id);
    const acao = botao.dataset.action;
    const funcionario = funcionarios.find(item => item.id === id);
    if (!funcionario) return;

    if (acao === "editar") {
        if (!funcionario.pode_editar) return;
        abrirModalEdicao(funcionario);
        return;
    }

    if (acao === "excluir") {
        if (!funcionario.pode_excluir) return;
        const confirmar = await BPTAvisos.confirmar(
            `Deseja realmente excluir "${funcionario.nome}" (${funcionario.cargo_label})? Essa ação não pode ser desfeita.`
        );
        if (!confirmar) return;

        botao.disabled = true;
        botao.textContent = "Excluindo...";

        try {
            const dados = await requisitar(`${API_FUNCIONARIOS}/${id}`, {
                method: "DELETE"
            });
            await carregarFuncionarios();
            BPTAvisos.exibir(dados.mensagem || "Funcionário excluído com sucesso!", "sucesso");
        } catch (erro) {
            console.error("Erro ao excluir funcionário:", erro);
            BPTAvisos.exibir(erro.message, "erro");
            await carregarFuncionarios();
        }
    }
});

pesquisa.addEventListener("input", mostrarFuncionarios);
filtroCargo.addEventListener("change", mostrarFuncionarios);
filtroStatus.addEventListener("change", mostrarFuncionarios);

carregarFuncionarios();