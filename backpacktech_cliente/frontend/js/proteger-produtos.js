// Exige uma sessao ativa para visitar o catalogo e os detalhes.
// A verificacao real tambem ocorre na API /api/produtos.
document.documentElement.style.visibility = "hidden";

(async function protegerProdutos() {
    try {
        const resposta = await fetch(`${(window.location.port === "5500" ? "http://127.0.0.1:5000" : "")}/api/minha-conta`, {
            method: "GET",
            credentials: "include",
            cache: "no-store"
        });
        if (!resposta.ok) throw new Error("Sessao nao encontrada");
        document.documentElement.style.visibility = "";
    } catch (erro) {
        // Redireciona visitantes para o login e guarda a pagina de retorno.
        const pagina = window.location.pathname.split("/").pop();
        const destino = pagina + window.location.search;
        window.location.replace("login.html?voltar=" + encodeURIComponent(destino));
    }
})();
