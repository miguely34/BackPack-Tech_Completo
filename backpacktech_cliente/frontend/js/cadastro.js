
const formulario = document.getElementById("formCadastro");

formulario.addEventListener("submit", async function(event) {
    event.preventDefault();

    const nome = document.getElementById("nome").value.trim();
    const cpf = document.getElementById("cpf").value.trim();
    const email = document.getElementById("email").value.trim();
    const telefone = document.getElementById("telefone").value.trim();
    const senha = document.getElementById("senha").value;
    const confirmarSenha = document.getElementById("confirmarSenha").value;

    if (senha !== confirmarSenha) {
        BPTAvisos.exibir("As senhas não são iguais!", "atencao");
        return;
    }

    if (!document.getElementById("termos").checked) {
        BPTAvisos.exibir("Aceite os termos para continuar.", "atencao");
        return;
    }

    const botao = formulario.querySelector('button[type="submit"]');

    botao.disabled = true;
    botao.textContent = "Cadastrando...";

    try {
        const resposta = await fetch(`${(window.location.port === "5500" ? "http://127.0.0.1:5000" : "")}/api/clientes`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                nome,
                cpf,
                email,
                telefone,
                senha
            })
        });

        const resultado = await resposta.json();

        if (!resposta.ok) {
            throw new Error(resultado.erro || "Erro ao cadastrar.");
        }

        BPTAvisos.proximaPagina("Conta criada com sucesso!", "sucesso");

        formulario.reset();

        window.location.href = "login.html";

    } catch (erro) {
        BPTAvisos.exibir(erro.message || "Não foi possível conectar ao servidor.", "erro");
    } finally {
        botao.disabled = false;
        botao.textContent = "Criar minha conta";
    }
});
