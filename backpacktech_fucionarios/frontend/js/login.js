const formulario = document.getElementById("loginForm");
const senha = document.getElementById("senha");
const togglePassword = document.getElementById("togglePassword");
const mensagem = document.getElementById("mensagem");
const botaoEntrar = formulario.querySelector(".login-button");

// Mostrar ou esconder a senha
togglePassword.addEventListener("click", function () {
    if (senha.type === "password") {
        senha.type = "text";
        togglePassword.textContent = "Ocultar";
    } else {
        senha.type = "password";
        togglePassword.textContent = "Mostrar";
    }
});

// LOGIN REAL — SUPABASE (COM REDIRECIONAMENTO POR HIERARQUIA)
formulario.addEventListener("submit", async function (event) {
    event.preventDefault();

    const email = document.getElementById("email").value.trim();
    const senhaDigitada = senha.value;

    if (!email || !senhaDigitada) {
        mensagem.textContent = "Preencha todos os campos.";
        return;
    }

    botaoEntrar.disabled = true;
    botaoEntrar.textContent = "Entrando...";
    mensagem.textContent = "Verificando credenciais...";

    try {
        const resposta = await fetch(((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/login"), {
            method: "POST",
            credentials: "include",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                email: email,
                senha: senhaDigitada
            })
        });

        const dados = await resposta.json().catch(() => ({}));

        if (!resposta.ok) {
            mensagem.textContent = dados.erro || "Não foi possível realizar o login.";
            return;
        }

        senha.value = "";
        mensagem.textContent = "Login realizado com sucesso!";

        const destino = dados.funcionario?.pagina_inicial || "painel.html";
        window.location.href = destino;
    } catch (erro) {
        console.error("Erro na comunicação com a API:", erro);
        mensagem.textContent = "Não foi possível conectar ao servidor.";
    } finally {
        botaoEntrar.disabled = false;
        botaoEntrar.textContent = "Entrar";
    }
});