// Garante o link Clientes na sidebar, marca a página ativa e reaplica a hierarquia.
(function () {
    const nav = document.querySelector(".sidebar nav");
    if (!nav) return;

    if (!nav.querySelector('a[href="clientes.html"]')) {
        const link = document.createElement("a");
        link.href = "clientes.html";
        link.className = "menu-item";
        link.textContent = "♧ Clientes";
        const pedidos = nav.querySelector('a[href="pedidos.html"]');
        if (pedidos) pedidos.insertAdjacentElement("afterend", link);
        else nav.appendChild(link);
    }

    // ETAPA 4.5 — link Combos
    if (!nav.querySelector('a[href="combos.html"]')) {
        const link = document.createElement("a");
        link.href = "combos.html";
        link.className = "menu-item";
        link.textContent = "▣ Combos";
        const pedidos = nav.querySelector('a[href="pedidos.html"]');
        if (pedidos) pedidos.insertAdjacentElement("afterend", link);
        else nav.appendChild(link);
    }

    const paginaAtual = window.location.pathname.split("/").pop();
    nav.querySelectorAll(".menu-item").forEach(item => {
        item.classList.toggle("active", item.getAttribute("href") === paginaAtual);
    });

    if (window.usuarioSessao && typeof window.aplicarHierarquiaInterface === "function") {
        window.aplicarHierarquiaInterface(window.usuarioSessao);
    }
})();