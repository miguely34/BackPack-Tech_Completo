const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";
const API_CONTA = `${API_BASE}/api/minha-conta`;

const formulario = document.getElementById("form-perfil");
const mensagem = document.getElementById("mensagem-perfil");
const botaoSalvar = formulario.querySelector('button[type="submit"]');

document.getElementById("cpf").readOnly = true;

function formatarMoeda(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL"
    });
}

function nomeMetodoPagamento(metodo) {
    const mapa = {
        PIX: "PIX",
        CARTAO_CREDITO: "Cartão de crédito",
        CARTAO_DEBITO: "Cartão de débito"
    };
    return mapa[String(metodo || "").toUpperCase()] || metodo;
}

function estiloStatusPedido(status) {
    const s = String(status || "").toUpperCase();
    if (s === "PAGO") return { bg: "#172e4c", cor: "#93c5fd", texto: "PAGO" };
    if (s === "CONCLUIDO") return { bg: "#123b2a", cor: "#4ade80", texto: "CONCLUÍDO" };
    if (s === "CANCELADO") return { bg: "#451d23", cor: "#fb7185", texto: "CANCELADO" };
    return { bg: "#34302a", cor: "#fbbf24", texto: "PENDENTE" };
}

// ======================================
// CARREGAR DADOS DO CLIENTE
// ======================================

async function carregarPerfil() {
    try {
        const resposta = await fetch(API_CONTA, {
            method: "GET",
            credentials: "include",
            cache: "no-store"
        });

        const dados = await resposta.json();

        if (resposta.status === 401) {
            BPTAvisos.proximaPagina("Faça login para acessar sua conta.", "atencao");
            window.location.href = "login.html";
            return;
        }

        if (!resposta.ok) {
            throw new Error(dados.erro || "Erro ao carregar perfil.");
        }

        const cliente = dados.cliente;

        document.getElementById("nome").value = cliente.nome || "";
        document.getElementById("email").value = cliente.email || "";
        document.getElementById("cpf").value = cliente.cpf || "";
        document.getElementById("telefone").value = cliente.telefone || "";

        document.getElementById("nome-menu").textContent = cliente.nome || "Cliente";
        document.getElementById("email-menu").textContent = cliente.email || "";
        document.querySelector(".avatar-cliente").textContent =
            cliente.nome ? cliente.nome.charAt(0).toUpperCase() : "C";
    } catch (erro) {
        console.error("Erro ao carregar perfil:", erro);
        mensagem.textContent = erro.message;
    }
}

// ======================================
// SALVAR ALTERAÇÕES NO SUPABASE
// ======================================

formulario.addEventListener("submit", async function (event) {
    event.preventDefault();

    const cliente = {
        nome: document.getElementById("nome").value.trim(),
        email: document.getElementById("email").value.trim(),
        telefone: document.getElementById("telefone").value.trim()
    };

    if (!cliente.nome || !cliente.email) {
        mensagem.textContent = "Preencha nome e e-mail.";
        return;
    }

    botaoSalvar.disabled = true;
    botaoSalvar.textContent = "Salvando...";
    mensagem.textContent = "";

    try {
        const resposta = await fetch(API_CONTA, {
            method: "PUT",
            credentials: "include",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(cliente)
        });

        const dados = await resposta.json();

        if (resposta.status === 401) {
            BPTAvisos.proximaPagina("Sua sessão terminou. Faça login novamente.", "atencao");
            window.location.href = "login.html";
            return;
        }

        if (!resposta.ok) {
            throw new Error(dados.erro || "Erro ao salvar alterações.");
        }

        mensagem.textContent = "Dados atualizados com sucesso!";
        await carregarPerfil();
    } catch (erro) {
        console.error("Erro ao salvar perfil:", erro);
        mensagem.textContent = erro.message;
    } finally {
        botaoSalvar.disabled = false;
        botaoSalvar.textContent = "Salvar alterações";
    }
});

// ======================================
// MODAL DE CONFIRMAÇÃO DE PAGAMENTO NO HISTÓRICO
// ======================================

function abrirModalConfirmarPedidoHistorico(pedido) {
    document.getElementById("modalConfirmarHistorico")?.remove();

    const overlay = document.createElement("div");
    overlay.id = "modalConfirmarHistorico";
    overlay.style.cssText = [
        "position: fixed", "inset: 0", "z-index: 999",
        "background: rgba(0, 0, 0, 0.78)", "display: flex",
        "align-items: center", "justify-content: center", "padding: 20px"
    ].join(";");

    const caixa = document.createElement("div");
    caixa.setAttribute("role", "dialog");
    caixa.setAttribute("aria-modal", "true");
    caixa.style.cssText = [
        "background: #191a1e", "border: 1px solid #303136", "border-radius: 12px",
        "width: 100%", "max-width: 480px", "padding: 26px", "color: #ffffff",
        "box-shadow: 0 20px 60px rgba(0,0,0,0.55)"
    ].join(";");

    const titulo = document.createElement("h3");
    titulo.textContent = `Confirmar pagamento — Pedido #${pedido.id}`;
    titulo.style.cssText = "font-size: 20px; margin-bottom: 10px;";

    const detalhes = document.createElement("p");
    detalhes.style.cssText = "color: #a1a1aa; font-size: 14px; margin-bottom: 18px; line-height: 1.6;";
    detalhes.textContent = `Valor total: ${formatarMoeda(pedido.total)}. Escolha ou confirme a forma de pagamento abaixo para aprovar este pedido.`;

    const labelMetodo = document.createElement("label");
    labelMetodo.setAttribute("for", "selectMetodoHistorico");
    labelMetodo.textContent = "Forma de pagamento";
    labelMetodo.style.cssText = "display: block; font-size: 13px; color: #e4e4e7; margin-bottom: 8px; font-weight: 600;";

    const selectMetodo = document.createElement("select");
    selectMetodo.id = "selectMetodoHistorico";
    selectMetodo.style.cssText = [
        "width: 100%", "padding: 12px", "background: #101114", "color: #ffffff",
        "border: 1px solid #353535", "border-radius: 7px", "font-size: 14px", "margin-bottom: 16px"
    ].join(";");

    const opcoes = [
        ["PIX", "PIX (Instantâneo)"],
        ["CARTAO_CREDITO", "Cartão de crédito"],
        ["CARTAO_DEBITO", "Cartão de débito"]
    ];
    opcoes.forEach(([valor, rotulo]) => {
        const opt = document.createElement("option");
        opt.value = valor;
        opt.textContent = rotulo;
        selectMetodo.appendChild(opt);
    });
    if (pedido.metodo_pagamento && opcoes.some(([v]) => v === pedido.metodo_pagamento)) {
        selectMetodo.value = pedido.metodo_pagamento;
    }

    const erroBox = document.createElement("p");
    erroBox.style.cssText = "color: #fb7185; font-size: 13px; margin-bottom: 12px; display: none;";

    const botoes = document.createElement("div");
    botoes.style.cssText = "display: flex; gap: 10px; justify-content: flex-end; margin-top: 10px;";

    const btnFechar = document.createElement("button");
    btnFechar.type = "button";
    btnFechar.textContent = "Voltar";
    btnFechar.style.cssText = [
        "padding: 11px 16px", "background: #303136", "color: #ffffff",
        "border: none", "border-radius: 7px", "cursor: pointer", "font-size: 13px"
    ].join(";");

    const btnConfirmar = document.createElement("button");
    btnConfirmar.type = "button";
    btnConfirmar.textContent = "Confirmar pagamento";
    btnConfirmar.style.cssText = [
        "padding: 11px 18px", "background: #16a34a", "color: #ffffff",
        "border: none", "border-radius: 7px", "cursor: pointer", "font-size: 13px", "font-weight: bold"
    ].join(";");

    btnFechar.addEventListener("click", () => overlay.remove());
    overlay.addEventListener("click", e => {
        if (e.target === overlay && !btnConfirmar.disabled) overlay.remove();
    });

    btnConfirmar.addEventListener("click", async () => {
        erroBox.style.display = "none";
        btnConfirmar.disabled = true;
        btnFechar.disabled = true;
        btnConfirmar.textContent = "Confirmando...";

        try {
            const resposta = await fetch(
                `${API_BASE}/api/meus-pedidos/${pedido.id}/confirmar-pagamento`,
                {
                    method: "POST",
                    credentials: "include",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        metodo_pagamento: selectMetodo.value
                    })
                }
            );

            const dados = await resposta.json().catch(() => ({}));

            if (resposta.status === 401) {
                window.location.href = "login.html";
                return;
            }

            if (!resposta.ok) {
                throw new Error(dados.erro || "Não foi possível confirmar o pagamento.");
            }

            overlay.remove();
            await Promise.all([carregarPedidos(), carregarLicencas()]);
            BPTAvisos.exibir(dados.mensagem || `Pagamento do pedido #${pedido.id} confirmado!`, "sucesso");
        } catch (erro) {
            console.error("Erro ao confirmar pagamento no histórico:", erro);
            erroBox.textContent = erro.message;
            erroBox.style.display = "block";
            btnConfirmar.disabled = false;
            btnFechar.disabled = false;
            btnConfirmar.textContent = "Confirmar pagamento";
        }
    });

    botoes.append(btnFechar, btnConfirmar);
    caixa.append(titulo, detalhes, labelMetodo, selectMetodo, erroBox, botoes);
    overlay.appendChild(caixa);
    document.body.appendChild(overlay);
}

async function cancelarPedidoHistorico(pedido, botao) {
    if (!await BPTAvisos.confirmar(`Deseja realmente cancelar o pedido #${pedido.id}?`)) {
        return;
    }

    botao.disabled = true;
    botao.textContent = "Cancelando...";

    try {
        const resposta = await fetch(
            `${API_BASE}/api/meus-pedidos/${pedido.id}/cancelar`,
            {
                method: "POST",
                credentials: "include"
            }
        );

        const dados = await resposta.json().catch(() => ({}));

        if (resposta.status === 401) {
            window.location.href = "login.html";
            return;
        }

        if (!resposta.ok) {
            throw new Error(dados.erro || "Não foi possível cancelar o pedido.");
        }

        await Promise.all([carregarPedidos(), carregarLicencas()]);
        BPTAvisos.exibir(dados.mensagem || `Pedido #${pedido.id} cancelado.`, "sucesso");
    } catch (erro) {
        console.error("Erro ao cancelar pedido:", erro);
        BPTAvisos.exibir(erro.message, "erro");
        botao.disabled = false;
        botao.textContent = "Cancelar pedido";
    }
}

// ======================================
// HISTÓRICO DE COMPRAS
// ======================================

async function carregarPedidos() {
    const lista = document.getElementById("lista-pedidos");
    lista.innerHTML = "<p>Carregando pedidos...</p>";

    try {
        const resposta = await fetch(`${API_BASE}/api/meus-pedidos`, {
            method: "GET",
            credentials: "include",
            cache: "no-store"
        });

        const dados = await resposta.json();

        if (resposta.status === 401) {
            window.location.href = "login.html";
            return;
        }

        if (!resposta.ok) {
            throw new Error(dados.erro || "Erro ao carregar pedidos.");
        }

        const pedidos = dados.pedidos || [];
        lista.innerHTML = "";

        if (pedidos.length === 0) {
            lista.innerHTML = `
                <div class="lista-vazia">
                    <h3>Nenhuma compra realizada</h3>
                    <p>Seus pedidos aparecerão aqui após uma compra.</p>
                </div>
            `;
            return;
        }

        pedidos.forEach(pedido => {
            const card = document.createElement("div");
            card.className = "pedido-card";

            const titulo = document.createElement("h3");
            titulo.textContent = `Pedido #${pedido.id}`;

            const informacoes = document.createElement("div");
            informacoes.className = "pedido-informacao";

            const data = document.createElement("span");
            const dataOriginal = String(pedido.data || "").slice(0, 10);
            const dataFormatada = dataOriginal
                ? dataOriginal.split("-").reverse().join("/")
                : "Não informada";
            data.textContent = `Data: ${dataFormatada}`;

            const badgeInfo = estiloStatusPedido(pedido.status);
            const status = document.createElement("span");
            status.className = "status-pedido";
            status.textContent = badgeInfo.texto;
            status.style.background = badgeInfo.bg;
            status.style.color = badgeInfo.cor;

            informacoes.append(data, status);

            const valor = document.createElement("strong");
            valor.className = "pedido-total";
            valor.style.display = "block";
            valor.style.marginTop = "10px";
            valor.textContent = formatarMoeda(pedido.total);

            const itens = document.createElement("div");
            itens.className = "pedido-informacao";

            const descricaoProdutos = document.createElement("span");
            if (Array.isArray(pedido.produtos) && pedido.produtos.length > 0) {
                descricaoProdutos.textContent = pedido.produtos
                    .map(produto => `${produto.nome} (${produto.quantidade}x)`)
                    .join(", ");
            } else {
                descricaoProdutos.textContent = "Itens não registrados neste pedido.";
            }

            if (pedido.metodo_pagamento) {
                const pagInfo = document.createElement("span");
                pagInfo.textContent = `Pagamento: ${nomeMetodoPagamento(pedido.metodo_pagamento)} (${pedido.status_pagamento || "AGUARDANDO"})`;
                itens.append(descricaoProdutos, pagInfo);
            } else {
                itens.appendChild(descricaoProdutos);
            }

            card.append(titulo, informacoes, itens, valor);

            const statusUpper = String(pedido.status || "").toUpperCase();

            // ETAPA 4.7 — o histórico não usa as ações de compra normal para combos.
            if (pedido.id_combo) {
                titulo.textContent += ` • Combo #${pedido.id_combo}`;
                const link = document.createElement('a');
                link.href='combos.html'; link.textContent='Acompanhar compra empresarial';
                link.style.cssText='display:block;color:#93c5fd;margin-top:10px';card.appendChild(link);
            }
            if (statusUpper === "PENDENTE" && !pedido.id_combo) {
                const barraAcoes = document.createElement("div");
                barraAcoes.style.cssText = "display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; padding-top: 12px; border-top: 1px solid #2e2e34;";

                const btnConfirmar = document.createElement("button");
                btnConfirmar.type = "button";
                btnConfirmar.textContent = "Confirmar pagamento";
                btnConfirmar.style.cssText = [
                    "padding: 9px 15px", "background: #16a34a", "color: #ffffff",
                    "border: none", "border-radius: 6px", "font-size: 13px", "font-weight: 600", "cursor: pointer"
                ].join(";");
                btnConfirmar.addEventListener("click", () => abrirModalConfirmarPedidoHistorico(pedido));

                const btnCancelar = document.createElement("button");
                btnCancelar.type = "button";
                btnCancelar.textContent = "Cancelar pedido";
                btnCancelar.style.cssText = [
                    "padding: 9px 14px", "background: #451d23", "color: #fb7185",
                    "border: 1px solid #71303b", "border-radius: 6px", "font-size: 13px", "font-weight: 600", "cursor: pointer"
                ].join(";");
                btnCancelar.addEventListener("click", () => cancelarPedidoHistorico(pedido, btnCancelar));

                barraAcoes.append(btnConfirmar, btnCancelar);
                card.appendChild(barraAcoes);
            } else if (statusUpper === "PAGO") {
                const notaPago = document.createElement("p");
                notaPago.style.cssText = "color: #93c5fd; font-size: 12px; margin-top: 10px;";
                notaPago.textContent = "✓ Pagamento confirmado! Aguardando liberação da licença digital pela equipe.";
                card.appendChild(notaPago);
            }

            lista.appendChild(card);
        });
    } catch (erro) {
        console.error("Erro ao carregar pedidos:", erro);
        lista.textContent = "Não foi possível carregar os pedidos.";
    }
}

// ======================================
// REGISTRAR TELEMETRIA DE LICENÇA NO MONGODB
// ======================================

async function registrarTelemetriaNoSQL(idEntrega, acao, elementoContador) {
    if (!idEntrega) return;
    try {
        const resposta = await fetch(
            `${API_BASE}/api/minhas-licencas/${idEntrega}/registrar-acesso`,
            {
                method: "POST",
                credentials: "include",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ acao })
            }
        );
        if (!resposta.ok) return;
        const dados = await resposta.json();
        if (elementoContador && typeof dados.tentativas_ativacao === "number") {
            elementoContador.textContent =
                `Registros de ativação/acesso (MongoDB): ${dados.tentativas_ativacao}`;
        }
    } catch (erro) {
        console.warn("Aviso ao registrar telemetria:", erro);
    }
}

// ======================================
// MINHAS LICENÇAS — SUPABASE + MONGODB ATLAS
// ======================================

// ETAPA 4.8A — agrupamento visual, sem alterar o ciclo de vida das chaves.
function renderizarLicencasAgrupadas(lista, licencas, criarCard) {
    const grupos = new Map();
    const ordem = [];
    for (const l of licencas) {
        if (l.id_combo == null && l.unidade_combo == null) { ordem.push(l); continue; }
        const id = String(l.id_combo ?? `pedido-${l.pedido}`);
        if (!grupos.has(id)) { const g = {id, itens: []}; grupos.set(id,g); ordem.push(g); }
        grupos.get(id).itens.push(l);
    }
    for (const item of ordem) {
        if (!item.itens) { lista.append(criarCard(item)); continue; }
        const itens = item.itens, primeiro = itens[0];
        const detalhe = document.createElement('details'); detalhe.className = 'bpt-combo-licencas';
        const resumo = document.createElement('summary');
        const titulo = document.createElement('strong'); titulo.textContent = primeiro.id_combo != null ? `Combo #${primeiro.id_combo}` : `Combo • Pedido #${primeiro.pedido}`;
        const meta = document.createElement('span'); meta.className = 'bpt-combo-meta';
        const porProduto = new Map();
        itens.forEach(l => { const k=String(l.id_produto ?? l.produto); if (!porProduto.has(k)) porProduto.set(k, {nome:l.produto, itens:[]}); porProduto.get(k).itens.push(l); });
        const total = [...porProduto.values()].reduce((s,g)=>s+Number(g.itens[0].quantidade_comprada ?? g.itens.length),0);
        const liberadas = itens.filter(l=>Boolean(l.chave)).length;
        meta.textContent = `Pedido #${primeiro.pedido} • ${porProduto.size} software(s) • ${liberadas} de ${total} licenças disponíveis`;
        const bloco = document.createElement('span'); bloco.append(titulo,meta);
        const abrir = document.createElement('span'); abrir.className='bpt-combo-abrir'; abrir.textContent='Ver licenças';
        resumo.append(bloco,abrir); detalhe.append(resumo);
        const corpo=document.createElement('div'); corpo.className='bpt-combo-corpo'; detalhe.append(corpo);
        let montado=false;
        detalhe.addEventListener('toggle',()=>{
            abrir.textContent=detalhe.open?'Ocultar licenças':'Ver licenças';
            if(!detalhe.open||montado) return; montado=true;
            const ferramentas=document.createElement('div'); ferramentas.className='bpt-combo-ferramentas';
            const seletor=document.createElement('select'); seletor.setAttribute('aria-label','Filtrar software do combo'); seletor.add(new Option('Todos os softwares',''));
            for(const [k,g] of porProduto) seletor.add(new Option(g.nome,k));
            ferramentas.append(seletor);
            if(primeiro.id_combo!=null && liberadas===total && total>0){
                const csv=document.createElement('a'); csv.className='bpt-combo-csv'; csv.textContent='Baixar lista CSV'; csv.href=`${API_BASE}/api/combos/${encodeURIComponent(primeiro.id_combo)}/licencas.csv`; ferramentas.append(csv);
            }
            const cards=document.createElement('div'); const nav=document.createElement('div'); nav.className='bpt-combo-paginacao';
            const prev=document.createElement('button'), next=document.createElement('button'), info=document.createElement('span');
            prev.type=next.type='button'; prev.textContent='Anterior'; next.textContent='Próxima'; info.setAttribute('aria-live','polite'); nav.append(prev,info,next);
            corpo.append(ferramentas,cards,nav); let pagina=0; const limite=20;
            function exibir(){ const filtradas=seletor.value?porProduto.get(seletor.value).itens:itens; const paginas=Math.max(1,Math.ceil(filtradas.length/limite)); pagina=Math.max(0,Math.min(pagina,paginas-1)); cards.replaceChildren(); filtradas.slice(pagina*limite,(pagina+1)*limite).forEach(l=>cards.append(criarCard(l))); info.textContent=`Página ${pagina+1} de ${paginas} • ${filtradas.length} registro(s)`; prev.disabled=pagina===0; next.disabled=pagina+1>=paginas; }
            seletor.addEventListener('change',()=>{pagina=0;exibir();}); prev.addEventListener('click',()=>{pagina--;exibir();}); next.addEventListener('click',()=>{pagina++;exibir();}); exibir();
        });
        lista.append(detalhe);
    }
}

async function carregarLicencas() {
    const lista = document.getElementById("lista-licencas");
    lista.textContent = "Carregando licenças...";

    try {
        const resposta = await fetch(`${API_BASE}/api/minhas-licencas`, {
            method: "GET",
            credentials: "include",
            cache: "no-store"
        });

        const dados = await resposta.json();

        if (resposta.status === 401) {
            window.location.href = "login.html";
            return;
        }

        if (!resposta.ok) {
            throw new Error(dados.erro || "Erro ao carregar licenças.");
        }

        const licencas = dados.licencas || [];
        lista.innerHTML = "";

        if (licencas.length === 0) {
            lista.innerHTML = `
                <div class="lista-vazia">
                    <h3>Nenhuma licença encontrada</h3>
                    <p>Seus softwares comprados aparecerão aqui.</p>
                </div>
            `;
            return;
        }

        renderizarLicencasAgrupadas(lista, licencas, licenca => {
            const card = document.createElement("div");
            card.className = "licenca-card";

            const titulo = document.createElement("h3");
            // ETAPA 4.8 — numeração individual das licenças empresariais.
            titulo.textContent = licenca.produto + (licenca.unidade_combo ? ` • Licença ${licenca.unidade_combo}` : '');

            const pedido = document.createElement("p");
            pedido.textContent = `Pedido: #${licenca.pedido}`;

            const status = document.createElement("span");
            status.className = "status-licenca";
            status.textContent = licenca.status;

            card.append(titulo, pedido, status);

            if (licenca.chave) {
                const chave = document.createElement("p");
                chave.textContent = `Código de ativação: ${licenca.chave}`;
                card.appendChild(chave);

                const contadorTel = document.createElement("p");
                contadorTel.style.color = "#93c5fd";
                contadorTel.textContent =
                    `Registros de ativação/acesso (MongoDB): ${licenca.tentativas_ativacao ?? 0}`;
                card.appendChild(contadorTel);

                const acoes = document.createElement("div");
                acoes.style.display = "flex";
                acoes.style.gap = "10px";
                acoes.style.flexWrap = "wrap";
                acoes.style.marginTop = "12px";

                const btnCopiar = document.createElement("button");
                btnCopiar.type = "button";
                btnCopiar.className = "btn-salvar";
                btnCopiar.textContent = "Copiar e ativar chave";
                btnCopiar.addEventListener("click", async () => {
                    try {
                        if (navigator.clipboard) {
                            await navigator.clipboard.writeText(licenca.chave);
                        }
                    } catch (_) {}
                    await registrarTelemetriaNoSQL(
                        licenca.id_entrega,
                        "COPIA_ATIVACAO_CHAVE",
                        contadorTel
                    );
                    BPTAvisos.exibir(`Chave copiada e acesso registrado na telemetria: ${licenca.chave}`, "sucesso");
                });
                acoes.appendChild(btnCopiar);

                if (licenca.download) {
                    try {
                        const url = new URL(licenca.download);
                        if (["https:", "http:"].includes(url.protocol)) {
                            const link = document.createElement("a");
                            link.href = url.href;
                            link.textContent = "Baixar software";
                            link.target = "_blank";
                            link.rel = "noopener noreferrer";
                            link.style.display = "inline-flex";
                            link.style.alignItems = "center";
                            link.style.padding = "10px 16px";
                            link.style.borderRadius = "7px";
                            link.style.background = "#102b55";
                            link.style.color = "#93c5fd";
                            link.style.textDecoration = "none";
                            link.style.fontSize = "13px";
                            link.style.fontWeight = "bold";
                            link.addEventListener("click", () => {
                                registrarTelemetriaNoSQL(
                                    licenca.id_entrega,
                                    "DOWNLOAD_SOFTWARE",
                                    contadorTel
                                );
                            });
                            acoes.appendChild(link);
                        }
                    } catch (erro) {
                        console.warn("Link de download inválido.");
                    }
                }

                card.appendChild(acoes);
            }

            return card;
        });
    } catch (erro) {
        console.error("Erro ao carregar licenças:", erro);
        lista.textContent = "Não foi possível carregar suas licenças.";
    }
}

carregarPerfil();
carregarPedidos();
carregarLicencas();