// Painel real da BackPack Tech — usa a sessão atual do funcionário.
const API_PAINEL = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/painel");
const API_SESSAO = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/sessao");

const botaoAtualizar = document.getElementById("atualizarPainel");
const mensagemPainel = document.getElementById("mensagemPainel");
const tabelaPedidos = document.getElementById("tabelaPedidosRecentes");

function escrever(id, texto) {
    document.getElementById(id).textContent = String(texto);
}

function moeda(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL"
    });
}

function formatarData(valor) {
    if (!valor) return "—";
    const data = new Date(valor);
    if (Number.isNaN(data.getTime())) return "—";
    return data.toLocaleDateString("pt-BR");
}

function criarCelula(linha, conteudo) {
    const celula = document.createElement("td");
    celula.textContent = conteudo;
    linha.appendChild(celula);
    return celula;
}

const nomesStatus = {
    PENDENTE: "Pendente",
    PAGO: "Pago",
    CONCLUIDO: "Concluído",
    CANCELADO: "Cancelado"
};

const classesStatus = {
    PENDENTE: "pending",
    PAGO: "paid",
    CONCLUIDO: "approved",
    CANCELADO: "canceled"
};

function resumoProdutos(itens) {
    if (!Array.isArray(itens) || !itens.length) return "Sem itens cadastrados";
    const partes = itens.slice(0, 2).map(item => {
        const quantidade = Number(item.quantidade || 1);
        return `${quantidade}× ${item.nome}`;
    });
    if (itens.length > 2) partes.push(`+${itens.length - 2} item(ns)`);
    return partes.join(", ");
}

function preencherTabela(pedidos) {
    tabelaPedidos.replaceChildren();
    if (!Array.isArray(pedidos) || pedidos.length === 0) {
        const linha = document.createElement("tr");
        const celula = criarCelula(linha, "Nenhum pedido registrado.");
        celula.colSpan = 6;
        celula.className = "tabela-vazia";
        tabelaPedidos.appendChild(linha);
        return;
    }

    pedidos.forEach(pedido => {
        const linha = document.createElement("tr");
        criarCelula(linha, `#${pedido.id}`);
        criarCelula(linha, pedido.cliente || "Cliente não identificado");
        criarCelula(linha, resumoProdutos(pedido.produtos));
        criarCelula(linha, moeda(pedido.total));

        const colunaStatus = document.createElement("td");
        const status = String(pedido.status || "").toUpperCase();
        const etiqueta = document.createElement("span");
        etiqueta.className = `status ${classesStatus[status] || "unknown"}`;
        etiqueta.textContent = nomesStatus[status] || (status || "Não informado");
        colunaStatus.appendChild(etiqueta);
        linha.appendChild(colunaStatus);

        criarCelula(linha, formatarData(pedido.data));
        tabelaPedidos.appendChild(linha);
    });
}

function mostrarIndicadores(dados) {
    const resumo = dados.resumo;
    escrever("produtosAtivos", resumo.produtos.ativos);
    escrever("totalProdutos", `Total de produtos cadastrados: ${resumo.produtos.total}`);
    escrever("totalPedidos", resumo.pedidos.total);
    escrever("totalClientes", resumo.clientes);
    escrever("valorPago", moeda(resumo.valor_marcado_pago));
    escrever("pedidosPendentes", resumo.pedidos.pendentes);
    escrever("pedidosPagos", resumo.pedidos.pagos);
    escrever("pedidosConcluidos", resumo.pedidos.concluidos);
    escrever("pedidosCancelados", resumo.pedidos.cancelados);
    preencherTabela(dados.pedidos_recentes);
}

async function carregarPainel() {
    botaoAtualizar.disabled = true;
    botaoAtualizar.textContent = "Atualizando...";
    mensagemPainel.textContent = "Consultando dados no Supabase...";
    mensagemPainel.classList.remove("erro");

    try {
        const resposta = await fetch(API_PAINEL, {
            method: "GET",
            credentials: "include",
            cache: "no-store"
        });

        if (resposta.status === 401) {
            window.location.replace("login.html");
            return;
        }

        const dados = await resposta.json();
        if (!resposta.ok) {
            throw new Error(dados.erro || "Não foi possível carregar o painel.");
        }

        mostrarIndicadores(dados);
        mensagemPainel.textContent = "Dados carregados do Supabase.";
        escrever("atualizadoEm", `Última atualização: ${new Date().toLocaleString("pt-BR")}`);
    } catch (erro) {
        console.error("Erro ao consultar painel:", erro);
        mensagemPainel.textContent = `Erro ao carregar painel: ${erro.message}`;
        mensagemPainel.classList.add("erro");
    } finally {
        botaoAtualizar.disabled = false;
        botaoAtualizar.textContent = "↻ Atualizar dados";
    }
}

async function carregarNomeFuncionario() {
    try {
        const resposta = await fetch(API_SESSAO, {
            credentials: "include",
            cache: "no-store"
        });
        if (!resposta.ok) return;
        const dados = await resposta.json();
        const nome = dados.funcionario?.nome;
        if (nome) {
            escrever("nomeFuncionario", nome);
            escrever("avatarFuncionario", nome.trim().slice(0, 1).toUpperCase());
        }
    } catch (erro) {
        console.debug("Nome do funcionário indisponível:", erro);
    }
}

botaoAtualizar.addEventListener("click", carregarPainel);
carregarNomeFuncionario();
carregarPainel();
