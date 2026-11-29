// BACKPACK TECH — CLIENTES REAIS (SUPABASE)
const API_CLIENTES = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/clientes");
const PERMITIR_EDICAO = true;

const listaClientes = document.getElementById("listaClientes");
const pesquisaCliente = document.getElementById("pesquisaCliente");
const modalCliente = document.getElementById("modalCliente");
const formCliente = document.getElementById("formCliente");
const salvarCliente = document.getElementById("salvarCliente");
const tituloModalCliente = document.getElementById("tituloModalCliente");
let clientes = [];
let cpfSelecionado = null;

function somenteDigitos(texto) { return String(texto || "").replace(/\D/g, ""); }
function formatarCpf(cpf) {
    const valor = somenteDigitos(cpf);
    return valor.length === 11
        ? valor.replace(/^(\d{3})(\d{3})(\d{3})(\d{2})$/, "$1.$2.$3-$4")
        : String(cpf || "—");
}
function ocultarCpf(cpf) {
    const valor = somenteDigitos(cpf);
    return valor.length === 11 ? `***.***.${valor.slice(6, 9)}-${valor.slice(9)}` : "—";
}
function formatarTelefone(telefone) {
    const numero = somenteDigitos(telefone);
    if (numero.length === 11) return numero.replace(/^(\d{2})(\d{5})(\d{4})$/, "($1) $2-$3");
    if (numero.length === 10) return numero.replace(/^(\d{2})(\d{4})(\d{4})$/, "($1) $2-$3");
    return telefone || "—";
}
function celula(linha, conteudo) {
    const td = document.createElement("td");
    td.textContent = String(conteudo);
    linha.appendChild(td);
    return td;
}

function atualizarIndicadores() {
    const comTelefone = clientes.filter(c => somenteDigitos(c.telefone).length > 0).length;
    document.getElementById("totalClientes").textContent = clientes.length;
    document.getElementById("comTelefone").textContent = comTelefone;
    document.getElementById("semTelefone").textContent = clientes.length - comTelefone;
}

function renderizarClientes() {
    const termo = pesquisaCliente.value.trim().toLocaleLowerCase("pt-BR");
    const digitos = somenteDigitos(termo);
    const filtrados = clientes.filter(c =>
        String(c.nome || "").toLocaleLowerCase("pt-BR").includes(termo) ||
        String(c.email || "").toLocaleLowerCase("pt-BR").includes(termo) ||
        (digitos.length > 0 && somenteDigitos(c.cpf).includes(digitos))
    );
    document.getElementById("totalFiltrados").textContent = filtrados.length;
    document.getElementById("contadorClientes").textContent = `${filtrados.length} cliente(s) encontrado(s).`;
    listaClientes.innerHTML = "";

    if (!filtrados.length) {
        const tr = document.createElement("tr");
        const td = celula(tr, "Nenhum cliente encontrado.");
        td.colSpan = 5;
        td.style.textAlign = "center";
        listaClientes.appendChild(tr);
        return;
    }
    filtrados.forEach(cliente => {
        const tr = document.createElement("tr");
        celula(tr, cliente.nome);
        celula(tr, ocultarCpf(cliente.cpf));
        celula(tr, cliente.email);
        celula(tr, formatarTelefone(cliente.telefone));
        const acoes = document.createElement("td");
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = PERMITIR_EDICAO ? "btn-edit" : "btn-view";
        btn.textContent = PERMITIR_EDICAO ? "Editar" : "Consultar";
        btn.addEventListener("click", () => abrirCliente(cliente));
        acoes.appendChild(btn);
        tr.appendChild(acoes);
        listaClientes.appendChild(tr);
    });
}

function fecharCliente() {
    modalCliente.style.display = "none";
    formCliente.reset();
    cpfSelecionado = null;
}
function abrirCliente(cliente) {
    cpfSelecionado = cliente.cpf;
    tituloModalCliente.textContent = PERMITIR_EDICAO ? "Editar cliente" : "Dados do cliente";
    document.getElementById("cpfCliente").value = formatarCpf(cliente.cpf);
    document.getElementById("nomeCliente").value = cliente.nome || "";
    document.getElementById("emailCliente").value = cliente.email || "";
    document.getElementById("telefoneCliente").value = formatarTelefone(cliente.telefone).replace("—", "");
    ["nomeCliente", "emailCliente", "telefoneCliente"].forEach(id => {
        document.getElementById(id).readOnly = !PERMITIR_EDICAO;
    });
    salvarCliente.hidden = !PERMITIR_EDICAO;
    modalCliente.style.display = "flex";
}

document.getElementById("fecharModalCliente").addEventListener("click", fecharCliente);
document.getElementById("cancelarCliente").addEventListener("click", fecharCliente);
modalCliente.addEventListener("click", e => { if (e.target === modalCliente) fecharCliente(); });
document.addEventListener("keydown", e => { if (e.key === "Escape") fecharCliente(); });

formCliente.addEventListener("submit", async evento => {
    evento.preventDefault();
    if (!PERMITIR_EDICAO || !cpfSelecionado) return;

    const nome = document.getElementById("nomeCliente").value.trim();
    const email = document.getElementById("emailCliente").value.trim();
    const telefone = document.getElementById("telefoneCliente").value.trim();
    const digitosTelefone = somenteDigitos(telefone);
    if (!nome || !email || (digitosTelefone && (digitosTelefone.length < 10 || digitosTelefone.length > 13))) {
        BPTAvisos.exibir("Confira nome, e-mail e telefone (10 a 13 dígitos).", "atencao");
        return;
    }

    salvarCliente.disabled = true;
    salvarCliente.textContent = "Salvando...";
    try {
        const resposta = await fetch(`${API_CLIENTES}/${encodeURIComponent(cpfSelecionado)}`, {
            method: "PUT", credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ nome, email, telefone })
        });
        if (resposta.status === 401) {
            window.location.replace("login.html");
            return;
        }
        const dados = await resposta.json();
        if (!resposta.ok) throw new Error(dados.erro || "Erro ao editar cliente.");
        fecharCliente();
        await carregarClientes();
        BPTAvisos.exibir(dados.mensagem || "Cliente atualizado com sucesso!", "sucesso");
    } catch (erro) {
        console.error("Erro ao editar cliente:", erro);
        BPTAvisos.exibir(erro.message, "erro");
    } finally {
        salvarCliente.disabled = false;
        salvarCliente.textContent = "Salvar alterações";
    }
});

async function carregarClientes() {
    listaClientes.innerHTML = "<tr><td colspan='5'>Carregando clientes...</td></tr>";
    try {
        const resposta = await fetch(API_CLIENTES, {
            method: "GET", credentials: "include", cache: "no-store"
        });
        if (resposta.status === 401) {
            window.location.replace("login.html");
            return;
        }
        const dados = await resposta.json();
        if (!resposta.ok) throw new Error(dados.erro || "Erro ao consultar clientes.");
        clientes = Array.isArray(dados.clientes) ? dados.clientes : [];
        atualizarIndicadores();
        renderizarClientes();
    } catch (erro) {
        console.error("Erro ao carregar clientes:", erro);
        listaClientes.innerHTML = "";
        const tr = document.createElement("tr");
        const td = celula(tr, `Não foi possível carregar clientes: ${erro.message}`);
        td.colSpan = 5;
        listaClientes.appendChild(tr);
        document.getElementById("contadorClientes").textContent = "";
    }
}

pesquisaCliente.addEventListener("input", renderizarClientes);
carregarClientes();
