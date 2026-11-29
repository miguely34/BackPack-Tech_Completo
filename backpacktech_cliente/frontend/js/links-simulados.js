// Links que ainda não têm página própria (versão somente front-end):
// exibem um aviso de demonstração em vez de não fazer nada.
document.addEventListener("click", function (event) {

    const link = event.target.closest('a[href="#"]');

    if (!link) {
        return;
    }

    event.preventDefault();

    BPTAvisos.exibir("Conteúdo de demonstração: esta página ainda não está disponível nesta versão.", "info");

});
