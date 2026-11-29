const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";
const API_PRODUTOS = `${API_BASE}/api/produtos`;

let produtos = [];

function quebrarTituloCapa(nome, maxChars = 23) {
    const limpo = String(nome || "Software")
        .replace(/\(.*?\)/g, "")
        .replace(/\s*-\s*/g, " ")
        .trim();
    const palavras = limpo.split(/\s+/).filter(Boolean);
    const linhas = [];
    let atual = "";

    for (const palavra of palavras) {
        const candidato = atual ? `${atual} ${palavra}` : palavra;
        if (candidato.length <= maxChars || !atual) {
            atual = candidato;
        } else {
            linhas.push(atual);
            atual = palavra;
        }
    }
    if (atual) linhas.push(atual);

    if (linhas.length > 2) {
        let linha2 = linhas.slice(1).join(" ");
        if (linha2.length > maxChars) {
            linha2 = `${linha2.slice(0, maxChars - 1).trimEnd()}…`;
        }
        return [linhas[0], linha2];
    }

    return [linhas[0] || "Software", linhas[1] || ""];
}

// Gera capa SVG padronizada no tema escuro para todos os softwares do catálogo
function criarCapaSoftwareSVG(nome, categoriaNome, slug) {
    const paletas = {
        windows: { cor1: "#0c2d5c", cor2: "#0866ff", icone: "⊞" },
        antivirus: { cor1: "#083d38", cor2: "#00bfa5", icone: "🛡" },
        produtividade: { cor1: "#4a3308", cor2: "#ffb800", icone: "▤" },
        design: { cor1: "#3b1752", cor2: "#d879ff", icone: "✎" },
        engenharia: { cor1: "#4d1f12", cor2: "#ff754c", icone: "⌘" },
        utilitarios: { cor1: "#242730", cor2: "#9ca3af", icone: "⚙" }
    };
    const tema = paletas[slug] || paletas.utilitarios;
    const [linha1, linha2] = quebrarTituloCapa(nome, 23);

    const limparXml = txt => String(txt || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");

    const yLinha1 = linha2 ? 114 : 126;

    const svg = `
        <svg xmlns="http://www.w3.org/2000/svg" width="320" height="200" viewBox="0 0 320 200">
            <defs>
                <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
                    <stop offset="0%" stop-color="${tema.cor1}" />
                    <stop offset="100%" stop-color="#141519" />
                </linearGradient>
            </defs>
            <rect width="320" height="200" rx="14" fill="url(#bg)" stroke="${tema.cor2}" stroke-opacity="0.45" stroke-width="2" />
            <text x="160" y="68" text-anchor="middle" font-size="40" fill="${tema.cor2}" font-family="Arial, sans-serif">${tema.icone}</text>
            <text x="160" y="${yLinha1}" text-anchor="middle" font-size="18" font-weight="bold" fill="#ffffff" font-family="Arial, sans-serif">${limparXml(linha1)}</text>
            ${linha2 ? `<text x="160" y="138" text-anchor="middle" font-size="15" fill="#cbd5e1" font-family="Arial, sans-serif">${limparXml(linha2)}</text>` : ""}
            <text x="160" y="172" text-anchor="middle" font-size="11" letter-spacing="1.5" fill="${tema.cor2}" font-family="Arial, sans-serif">${limparXml(String(categoriaNome || "LICENÇA ESD").toUpperCase())}</text>
        </svg>
    `.trim();

    return `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`;
}

function resolverImagemProduto(nome, categoriaNome, slug) {
    return criarCapaSoftwareSVG(nome, categoriaNome, slug);
}

const produtosGrid = document.getElementById("produtosGrid");
const pesquisaProduto = document.getElementById("pesquisaProduto");
const filtroCategoria = document.getElementById("filtroCategoria");
const ordenacaoProduto = document.getElementById("ordenacaoProduto");
const quantidadeProdutos = document.getElementById("quantidadeProdutos");
const produtosVazio = document.getElementById("produtosVazio");

function formatarPreco(preco) {
    return Number(preco).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL"
    });
}

function escaparHTML(texto) {
    return String(texto ?? "").replace(/[&<>"']/g, caractere => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[caractere]);
}

function exibirProdutos(lista) {
    produtosGrid.innerHTML = "";
    quantidadeProdutos.textContent = `${lista.length} software(s) encontrado(s)`;

    if (lista.length === 0) {
        produtosVazio.style.display = "block";
        return;
    }

    produtosVazio.style.display = "none";

    lista.forEach(produto => {
        const card = document.createElement("div");
        card.classList.add("produto-card");

        const emEstoque = produto.estoque > 0;
        const textoEstoque = emEstoque
            ? `${produto.estoque} licença(s) disponível(is)`
            : "Esgotado";
        const corEstoque = emEstoque ? "#4ade80" : "#fb7185";
        const textoBotao = emEstoque
            ? "Ver detalhes do produto"
            : "Sem licenças disponíveis";

        card.innerHTML = `
            <div class="produto-imagem">
                <img
                    src="${produto.imagem}"
                    alt="${escaparHTML(produto.nome)}"
                >
            </div>

            <div class="produto-info">
                <span class="produto-categoria">
                    ${escaparHTML(produto.categoriaNome)}
                </span>

                <h3>${escaparHTML(produto.nome)}</h3>

                <p class="produto-descricao">
                    ${escaparHTML(produto.descricao)}
                </p>

                <p style="font-size: 12px; font-weight: 600; color: ${corEstoque}; margin-top: 10px;">
                    ● ${textoEstoque}
                </p>

                <p class="produto-preco">
                    ${formatarPreco(produto.preco)}
                </p>

                <button
                    class="produto-botao"
                    onclick="verDetalhes(${produto.id})"
                >
                    ${textoBotao}
                </button>
            </div>
        `;

        const foto = card.querySelector(".produto-imagem img");
        foto.addEventListener("error", () => { foto.src = produto.capaReserva; }, { once: true });
        produtosGrid.appendChild(card);
    });
}

function filtrarProdutos() {
    let lista = [...produtos];

    const texto = pesquisaProduto.value.trim().toLowerCase();
    const categoria = filtroCategoria.value;
    const ordenacao = ordenacaoProduto.value;

    lista = lista.filter(produto =>
        produto.nome.toLowerCase().includes(texto) ||
        produto.descricao.toLowerCase().includes(texto)
    );

    if (categoria !== "todos") {
        lista = lista.filter(produto => produto.categoria === categoria);
    }

    if (ordenacao === "menor-preco") {
        lista.sort((a, b) => a.preco - b.preco);
    } else if (ordenacao === "maior-preco") {
        lista.sort((a, b) => b.preco - a.preco);
    } else if (ordenacao === "nome") {
        lista.sort((a, b) => a.nome.localeCompare(b.nome));
    }

    exibirProdutos(lista);
}

async function carregarProdutos() {
    quantidadeProdutos.textContent = "Carregando softwares...";

    try {
        const resposta = await fetch(API_PRODUTOS, {
            credentials: "include",
            cache: "no-store"
        });
        const dados = await resposta.json();

        if (!resposta.ok) {
            throw new Error(dados.erro || "Erro ao carregar produtos.");
        }

        produtos = (dados.produtos || []).map(item => {
            const id = Number(item.id);
            const slug = item.categoria_slug || "utilitarios";
            const categoriaNome = item.categoria_nome || slug;
            return {
                id: id,
                nome: item.nome,
                descricao: item.descricao || "",
                preco: Number(item.preco),
                categoria: slug,
                categoriaNome: categoriaNome,
                estoque: Number(item.estoque ?? 0),
                imagem: item.tem_imagem ? `${API_PRODUTOS}/${id}/imagem` : resolverImagemProduto(item.nome, categoriaNome, slug),
                capaReserva: resolverImagemProduto(item.nome, categoriaNome, slug)
            };
        });

        if (localStorage.getItem("catalogoSupabaseV1") !== "ok") {
            localStorage.removeItem("carrinho");
            localStorage.setItem("catalogoSupabaseV1", "ok");
        }

        filtrarProdutos();
    } catch (erro) {
        console.error("Erro no catálogo:", erro);
        produtosGrid.innerHTML = "";
        produtosVazio.style.display = "none";
        quantidadeProdutos.textContent = "Não foi possível carregar os softwares.";
    }
}

pesquisaProduto.addEventListener("input", filtrarProdutos);
filtroCategoria.addEventListener("change", filtrarProdutos);
ordenacaoProduto.addEventListener("change", filtrarProdutos);

function verDetalhes(id) {
    window.location.href = `produto.html?id=${id}`;
}

carregarProdutos();