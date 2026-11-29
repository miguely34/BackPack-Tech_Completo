//guarda sessões

document.documentElement.style.visibility = "hidden";

window.aplicarHierarquiaInterface = function (usuario) {
    if (!usuario) return;

    // 1. Atualiza cabeçalho (.user-info) em todas as páginas com nome e cargo reais
    const avatar = document.querySelector(".user-info .user-avatar");
    const nomeEl = document.querySelector(".user-info strong");
    const cargoEl = document.querySelector(".user-info small");

    if (nomeEl && usuario.nome) nomeEl.textContent = usuario.nome;
    if (cargoEl && usuario.cargo_label) cargoEl.textContent = usuario.cargo_label;
    if (avatar && usuario.nome) {
        avatar.textContent = usuario.nome.trim().slice(0, 1).toUpperCase();
    }

    // 2. Oculta no menu lateral os itens que o cargo atual não pode acessar
    const permitidas = new Set(usuario.paginas_permitidas || []);
    document.querySelectorAll(".sidebar nav .menu-item").forEach(link => {
        const destino = link.getAttribute("href");
        if (destino && !permitidas.has(destino)) {
            link.style.display = "none";
        } else {
            link.style.display = "";
        }
    });
};

document.addEventListener("DOMContentLoaded", async function () {
    const paginaAtual = window.location.pathname.split("/").pop() || "painel.html";

    try {
        const resposta = await fetch(((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/sessao"), {
            method: "GET",
            credentials: "include",
            cache: "no-store"
        });

        if (!resposta.ok) {
            window.location.replace("login.html");
            return;
        }

        const dados = await resposta.json();
        const usuario = dados.funcionario;

        if (!dados.autenticado || !usuario) {
            window.location.replace("login.html");
            return;
        }

        const permitidas = Array.isArray(usuario.paginas_permitidas)
            ? usuario.paginas_permitidas
            : [];

        // Bloqueio direto de página não autorizada para a patente atual
        if (!permitidas.includes(paginaAtual)) {
            const destinoSeguro = usuario.pagina_inicial || "login.html";
            BPTAvisos.proximaPagina(`Acesso restrito: seu cargo (${usuario.cargo_label}) não possui permissão para acessar esta seção.`, "atencao");
            window.location.replace(destinoSeguro);
            return;
        }

        window.usuarioSessao = usuario;
        window.aplicarHierarquiaInterface(usuario);

        document.body.style.visibility = "visible";
        document.documentElement.style.visibility = "";
        document.dispatchEvent(new CustomEvent("sessaoValidada", { detail: usuario }));
    } catch (erro) {
        console.error("Erro ao verificar sessão:", erro);
        window.location.replace("login.html");
        return;
    }

    // Logout real encerrando cookie de sessão no Flask (todas as páginas)
    const botaoSair = document.querySelector(".logout");
    if (botaoSair) {
        botaoSair.addEventListener("click", async function (event) {
            event.preventDefault();
            try {
                await fetch(((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/logout"), {
                    method: "POST",
                    credentials: "include"
                });
            } catch (erro) {
                console.error("Erro ao encerrar sessão:", erro);
            } finally {
                window.location.replace("login.html");
            }
        });
    }
});