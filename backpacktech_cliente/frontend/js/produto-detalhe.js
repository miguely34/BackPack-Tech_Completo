const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";
const API_PRODUTOS = `${API_BASE}/api/produtos`;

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

    const yLinha1 = linha2 ? 155 : 170;

    const svg = `
        <svg xmlns="http://www.w3.org/2000/svg" width="420" height="280" viewBox="0 0 420 280">
            <defs>
                <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
                    <stop offset="0%" stop-color="${tema.cor1}" />
                    <stop offset="100%" stop-color="#141519" />
                </linearGradient>
            </defs>
            <rect width="420" height="280" rx="16" fill="url(#bg)" stroke="${tema.cor2}" stroke-opacity="0.5" stroke-width="2" />
            <text x="210" y="95" text-anchor="middle" font-size="56" fill="${tema.cor2}" font-family="Arial, sans-serif">${tema.icone}</text>
            <text x="210" y="${yLinha1}" text-anchor="middle" font-size="24" font-weight="bold" fill="#ffffff" font-family="Arial, sans-serif">${limparXml(linha1)}</text>
            ${linha2 ? `<text x="210" y="186" text-anchor="middle" font-size="18" fill="#cbd5e1" font-family="Arial, sans-serif">${limparXml(linha2)}</text>` : ""}
            <text x="210" y="236" text-anchor="middle" font-size="13" letter-spacing="2" fill="${tema.cor2}" font-family="Arial, sans-serif">${limparXml(String(categoriaNome || "LICENÇA ESD").toUpperCase())}</text>
        </svg>
    `.trim();

    return `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`;
}

function resolverImagemProduto(nome, categoriaNome, slug) {
    return criarCapaSoftwareSVG(nome, categoriaNome, slug);
}

const parametros = new URLSearchParams(window.location.search);
const idProduto = Number(parametros.get("id"));

let produtoAtual = null;

const nomeProduto = document.getElementById("nomeProduto");
const categoriaProduto = document.getElementById("categoriaProduto");
const descricaoProduto = document.getElementById("descricaoProduto");
const descricaoCompleta = document.getElementById("descricaoCompleta");
const precoProduto = document.getElementById("precoProduto");
const imagemProduto = document.getElementById("imagemProduto");
const breadcrumbProduto = document.getElementById("breadcrumbProduto");
const quantidadeProduto = document.getElementById("quantidadeProduto");
const botaoCarrinho = document.getElementById("btnAdicionarCarrinho");

function formatarPreco(preco) {
    return Number(preco).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL"
    });
}

function formatarChaveEspecificacao(chave) {
    return String(chave)
        .replace(/_/g, " ")
        .replace(/\b\w/g, letra => letra.toUpperCase());
}

function formatarValorEspecificacao(valor) {
    if (typeof valor === "boolean") return valor ? "Sim" : "Não";
    if (Array.isArray(valor)) return valor.join(", ");
    if (valor && typeof valor === "object") {
        return Object.entries(valor)
            .map(([k, v]) => `${formatarChaveEspecificacao(k)}: ${formatarValorEspecificacao(v)}`)
            .join(" | ");
    }
    return String(valor);
}

function renderizarEspecificacoesMongo(descricaoBase, especificacoes) {
    descricaoCompleta.innerHTML = "";

    const pDescricao = document.createElement("p");
    pDescricao.textContent =
        descricaoBase || "Consulte as informações da licença antes da compra.";
    descricaoCompleta.appendChild(pDescricao);

    if (!especificacoes || typeof especificacoes !== "object") return;

    const camposIgnorados = new Set(["id_produto_sql", "nome_software"]);
    const entradas = Object.entries(especificacoes).filter(
        ([chave, valor]) => !camposIgnorados.has(chave) && valor !== null && valor !== undefined && valor !== ""
    );

    if (entradas.length === 0) return;

    const tituloSpecs = document.createElement("h3");
    tituloSpecs.textContent = "Especificações Técnicas (MongoDB)";
    tituloSpecs.style.marginTop = "24px";
    tituloSpecs.style.marginBottom = "12px";
    tituloSpecs.style.color = "#ffffff";
    tituloSpecs.style.fontSize = "17px";
    descricaoCompleta.appendChild(tituloSpecs);

    const lista = document.createElement("ul");
    lista.style.listStyle = "none";
    lista.style.padding = "0";
    lista.style.display = "flex";
    lista.style.flexDirection = "column";
    lista.style.gap = "8px";

    entradas.forEach(([chave, valor]) => {
        const item = document.createElement("li");
        item.style.color = "#cccccc";
        item.style.fontSize = "14px";

        const rotulo = document.createElement("strong");
        rotulo.style.color = "#60a5fa";
        rotulo.textContent = `${formatarChaveEspecificacao(chave)}: `;

        item.appendChild(rotulo);
        item.appendChild(document.createTextNode(formatarValorEspecificacao(valor)));
        lista.appendChild(item);
    });

    descricaoCompleta.appendChild(lista);
}

async function carregarDetalhes() {
    botaoCarrinho.disabled = true;
    nomeProduto.textContent = "Carregando produto...";

    if (!Number.isInteger(idProduto) || idProduto <= 0) {
        nomeProduto.textContent = "Produto inválido";
        descricaoProduto.textContent = "Nenhum identificador de software válido foi informado.";
        imagemProduto.style.display = "none";
        return;
    }

    try {
        const resposta = await fetch(`${API_PRODUTOS}/${idProduto}`, {
            credentials: "include",
            cache: "no-store"
        });

        const dados = await resposta.json().catch(() => ({}));

        if (resposta.status === 404) {
            nomeProduto.textContent = "Produto não encontrado";
            descricaoProduto.textContent = "Este produto não está disponível.";
            imagemProduto.style.display = "none";
            return;
        }

        if (!resposta.ok) {
            throw new Error(dados.erro || "Erro ao carregar o produto.");
        }

        const encontrado = dados.produto;
        const slug = encontrado.categoria_slug || "utilitarios";
        const categoriaNome = encontrado.categoria_nome || slug;
        const estoqueDisponivel = Number(encontrado.estoque ?? 0);

        produtoAtual = {
            id: Number(encontrado.id),
            nome: encontrado.nome,
            descricao: encontrado.descricao || "",
            preco: Number(encontrado.preco),
            categoria: slug,
            categoriaNome: categoriaNome,
            estoque: estoqueDisponivel,
            imagem: encontrado.tem_imagem ? `${API_PRODUTOS}/${Number(encontrado.id)}/imagem` : resolverImagemProduto(encontrado.nome, categoriaNome, slug),
            capaReserva: resolverImagemProduto(encontrado.nome, categoriaNome, slug),
            especificacoes: encontrado.especificacoes || {}
        };

        document.title = `${produtoAtual.nome} | BackPack Tech`;

        nomeProduto.textContent = produtoAtual.nome;
        categoriaProduto.textContent = produtoAtual.categoriaNome;
        descricaoProduto.textContent = produtoAtual.descricao;
        precoProduto.textContent = formatarPreco(produtoAtual.preco);
        breadcrumbProduto.textContent = produtoAtual.nome;

        imagemProduto.onerror = () => {
            imagemProduto.onerror = null;
            imagemProduto.src = produtoAtual.capaReserva;
            produtoAtual.imagem = produtoAtual.capaReserva;
        };
        imagemProduto.src = produtoAtual.imagem;
        imagemProduto.alt = produtoAtual.nome;

        renderizarEspecificacoesMongo(produtoAtual.descricao, produtoAtual.especificacoes);

        if (estoqueDisponivel <= 0) {
            botaoCarrinho.disabled = true;
            botaoCarrinho.textContent = "Produto esgotado";
            quantidadeProduto.value = 0;
            quantidadeProduto.max = 0;
        } else {
            const limiteMax = Math.min(10, estoqueDisponivel);
            quantidadeProduto.max = limiteMax;
            quantidadeProduto.value = 1;
            botaoCarrinho.disabled = false;
            botaoCarrinho.textContent = `Adicionar ao carrinho (${estoqueDisponivel} disponível)`;
        }
    } catch (erro) {
        console.error("Erro ao carregar detalhes:", erro);
        nomeProduto.textContent = "Erro ao carregar produto";
        descricaoProduto.textContent = "Verifique se o servidor está funcionando.";
    }
}

document.getElementById("diminuirQuantidade").addEventListener("click", function () {
    let quantidade = Number(quantidadeProduto.value);
    if (quantidade > 1) {
        quantidadeProduto.value = quantidade - 1;
    }
});

document.getElementById("aumentarQuantidade").addEventListener("click", function () {
    let quantidade = Number(quantidadeProduto.value);
    const maximo = Math.min(10, produtoAtual ? produtoAtual.estoque : 10);
    if (quantidade < maximo) {
        quantidadeProduto.value = quantidade + 1;
    }
});

function adicionarCarrinho() {
    if (!produtoAtual) {
        BPTAvisos.exibir("Produto ainda não foi carregado!", "erro");
        return;
    }

    if (produtoAtual.estoque <= 0) {
        BPTAvisos.exibir("Este software está sem licenças disponíveis no momento.", "atencao");
        return;
    }

    if (localStorage.getItem("catalogoSupabaseV1") !== "ok") {
        localStorage.removeItem("carrinho");
        localStorage.setItem("catalogoSupabaseV1", "ok");
    }

    let carrinho = JSON.parse(localStorage.getItem("carrinho")) || [];
    const quantidade = Number(quantidadeProduto.value);
    const limiteMax = Math.min(10, produtoAtual.estoque);

    if (!Number.isInteger(quantidade) || quantidade < 1 || quantidade > limiteMax) {
        BPTAvisos.exibir(`Quantidade inválida! Limite disponível: ${limiteMax}.`, "atencao");
        return;
    }

    const produtoExistente = carrinho.find(item => item.id === produtoAtual.id);

    if (produtoExistente) {
        if (produtoExistente.quantidade + quantidade > limiteMax) {
            BPTAvisos.exibir(`Máximo permitido para este produto: ${limiteMax} unidade(s).`, "atencao");
            return;
        }
        produtoExistente.quantidade += quantidade;
    } else {
        carrinho.push({
            id: produtoAtual.id,
            nome: produtoAtual.nome,
            preco: produtoAtual.preco,
            imagem: produtoAtual.imagem,
            quantidade: quantidade
        });
    }

    localStorage.setItem("carrinho", JSON.stringify(carrinho));
    BPTAvisos.proximaPagina("Produto adicionado ao carrinho!", "sucesso");
    window.location.href = "carrinho.html";
}

if (!botaoCarrinho.getAttribute("onclick")) {
    botaoCarrinho.addEventListener("click", adicionarCarrinho);
}

carregarDetalhes();