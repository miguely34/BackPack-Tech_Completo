// Cabeçalho compartilhado da loja de clientes.
// O estado de login é confirmado pelo Flask, não pelo localStorage.
document.addEventListener("DOMContentLoaded", async () => {
    const entrar = document.getElementById("botaoEntrar");
    const conta = document.getElementById("contaUsuario");
    const nome = document.getElementById("nomeUsuario");
    const avatar = document.getElementById("avatarUsuario");
    const sair = document.getElementById("botaoSair");

    if (!entrar || !conta || !nome || !avatar || !sair) return;

    try {
        const resposta = await fetch(`${window.location.port === "5500" ? "http://127.0.0.1:5000" : ""}/api/minha-conta`, {
            credentials: "include",
            cache: "no-store"
        });
        if (resposta.ok) {
            const dados = await resposta.json();
            const nomeCompleto = String(dados?.cliente?.nome || "").trim();
            if (nomeCompleto) {
                const primeiroNome = nomeCompleto.split(/\s+/)[0];
                nome.textContent = primeiroNome;
                avatar.textContent = primeiroNome.charAt(0).toUpperCase();
                entrar.hidden = true;
                conta.hidden = false;
                sair.hidden = false;
            }
        }
    } catch (erro) {
        // Sem acesso ao Flask, a navegação continua disponível como visitante.
        console.warn("Não foi possível consultar a sessão:", erro);
    }

    sair.addEventListener("click", async () => {
        sair.disabled = true;
        try {
            const resposta = await fetch(`${window.location.port === "5500" ? "http://127.0.0.1:5000" : ""}/api/logout`, {
                method: "POST",
                credentials: "include"
            });
            if (!resposta.ok) throw new Error("O servidor recusou o logout.");
            localStorage.removeItem("usuarioLogado"); // resíduo do login simulado antigo
            window.location.href = "index.html";
        } catch (erro) {
            console.error("Não foi possível sair:", erro);
            BPTAvisos.exibir("Não foi possível sair da conta. Tente novamente.", "erro");
            sair.disabled = false;
        }
    });
});
