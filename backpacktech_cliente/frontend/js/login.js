
const formulario = document.getElementById("formLogin");
const botaoEntrar = formulario.querySelector('button[type="submit"]');

formulario.addEventListener("submit", async function (event) {
    event.preventDefault();

    const email = document.getElementById("email").value.trim();
    const senha = document.getElementById("senha").value;

    if (!email || !senha) {
        BPTAvisos.exibir("Preencha o e-mail e a senha.", "atencao");
        return;
    }

    botaoEntrar.disabled = true;
    botaoEntrar.textContent = "Verificando...";

    try {
        const resposta = await fetch(`${window.location.port === "5500" ? "http://127.0.0.1:5000" : ""}/api/login`, {
            method: "POST",
            credentials: "include",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ email, senha })
        });
        
        const resultado = await resposta.json().catch(() => ({}));

        if (!resposta.ok) {
            BPTAvisos.exibir(resultado.erro || "Não foi possível verificar o login.", "erro");
            return;
        }

        document.getElementById("senha").value = "";
        const voltar = new URLSearchParams(window.location.search).get("voltar");
        const retornoPermitido = voltar === "combos.html" || voltar === "produtos.html" ||
            /^produto\.html\?id=\d+$/.test(voltar || "");
        window.location.href = retornoPermitido ? voltar : "minha-conta.html";

        // Na próxima etapa, criaremos a sessão segura
        // antes de redirecionar para minha-conta.html.

    } catch (erro) {
        console.error("Falha de comunicação com a API de login.");
        BPTAvisos.exibir("Não foi possível conectar ao servidor. Verifique se o Flask está ligado.", "erro");
    } finally {
        botaoEntrar.disabled = false;
        botaoEntrar.textContent = "Entrar na minha conta";
    }
});
