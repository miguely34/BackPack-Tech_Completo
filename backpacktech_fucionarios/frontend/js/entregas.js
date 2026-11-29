// ============================================================================
// BACKPACK TECH — ENTREGAS DIGITAIS ESD (SUPABASE + MONGODB ATLAS)
// ============================================================================
const API_ENTREGAS = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/entregas");

const listaEntregas = document.getElementById("listaEntregas");
const pesquisa = document.getElementById("pesquisaEntrega");
const filtroStatus = document.getElementById("filtroStatus");
const modal = document.getElementById("modalEntrega");
const formulario = document.getElementById("formEntrega");
const campoChave = document.getElementById("chaveAtivacao");
const campoLink = document.getElementById("linkDownload");
const campoDataLiberacao = document.getElementById("dataLiberacao");
const campoDataExpiracao = document.getElementById("dataExpiracao");
const campoResponsavel = document.getElementById("responsavel");
const campoStatus = document.getElementById("statusEntrega");
const botaoSalvar = document.getElementById("btnSalvarEntrega");
const contador = document.getElementById("contadorEntregas");

let entregas = [];
let responsaveis = [];
let usuarioAtual = "";
let entregaSelecionada = null;

const ROTULOS_STATUS = {
    AGUARDANDO_LIBERACAO: "Aguardando liberação",
    ENVIADA_EMAIL: "Enviada por e-mail",
    ATIVADA: "Ativada",
    REVOGADA: "Revogada"
};

const CLASSES_STATUS = {
    AGUARDANDO_LIBERACAO: "aguardando",
    ENVIADA_EMAIL: "rota",
    ATIVADA: "entregue",
    REVOGADA: "cancelada"
};

function formatarDataBr(valor) {
    if (!valor) return "—";
    const partes = String(valor).slice(0, 10).split("-");
    return partes.length === 3 ? `${partes[2]}/${partes[1]}/${partes[0]}` : valor;
}

function popularResponsaveis(selecionado) {
    campoResponsavel.replaceChildren();
    const lista = Array.from(
        new Set([usuarioAtual, selecionado, ...responsaveis].filter(Boolean))
    );
    if (!lista.length) {
        campoResponsavel.add(new Option("Equipe BackPack Tech", "Equipe BackPack Tech"));
        return;
    }
    lista.forEach(nome => campoResponsavel.add(new Option(nome, nome)));
    campoResponsavel.value = selecionado || usuarioAtual || lista[0];
}

function atualizarIndicadores() {
    document.getElementById("totalEntregas").textContent = entregas.length;
    document.getElementById("aguardandoLiberacao").textContent =
        entregas.filter(e => e.status === "AGUARDANDO_LIBERACAO").length;
    document.getElementById("licencasLiberadas").textContent =
        entregas.filter(e => e.status === "ENVIADA_EMAIL" || e.status === "ATIVADA").length;
    document.getElementById("licencasRevogadas").textContent =
        entregas.filter(e => e.status === "REVOGADA").length;
}

function mostrarMensagemTabela(texto) {
    listaEntregas.replaceChildren();
    const linha = document.createElement("tr");
    const coluna = document.createElement("td");
    coluna.colSpan = 8;
    coluna.style.textAlign = "center";
    coluna.style.color = "#aaa";
    coluna.textContent = texto;
    linha.appendChild(coluna);
    listaEntregas.appendChild(linha);
}

// ETAPA 4.8A — uma linha por combo, detalhes paginados somente ao expandir.
function linhaComboAgrupado(itens, todas) {
    const e=itens[0], tr=document.createElement('tr'); tr.className='bpt-combo-linha';
    const td=(texto)=>{const c=document.createElement('td'); c.textContent=texto;tr.append(c);return c;};
    const sub=(c,texto)=>{const s=document.createElement('span');s.className='subinfo-celula';s.textContent=texto;c.append(s);};
    const produtos=new Set(todas.map(x=>String(x.id_produto??x.produto)));
    const liberadas=todas.filter(x=>['ENVIADA_EMAIL','ATIVADA'].includes(x.status)).length;
    td(`Combo #${e.id_combo}`); const p=td(`#${e.id_pedido}`);sub(p,`Pedido: ${e.status_pedido}`);
    const c=td(e.cliente);if(e.cliente_email)sub(c,e.cliente_email);
    const prod=td(`${produtos.size} software(s)`);sub(prod,`${todas.length} licenças`);
    const chave=td(`${liberadas} de ${todas.length} liberadas`);sub(chave,`${todas.reduce((s,x)=>s+(Number(x.tentativas_ativacao)||0),0)} acessos registrados`);
    const datas=todas.map(x=>x.data_liberacao).filter(Boolean).sort();td(datas.length?formatarDataBr(datas[datas.length-1]):'—');
    const st=td('');const estados=new Set(todas.map(x=>x.status));const status=estados.size===1?todas[0].status:null;
    const tag=document.createElement('span'); tag.className=`status ${status?CLASSES_STATUS[status]||'aguardando':'aguardando'}`;tag.textContent=status?(status==='ENVIADA_EMAIL'?'Liberadas':ROTULOS_STATUS[status]||status):'Status variados';st.append(tag);
    const a=td('');const btn=document.createElement('button');btn.type='button';btn.className='btn-edit';btn.textContent='Ver licenças';btn.setAttribute('aria-expanded','false');a.append(btn);
    const detalhe=document.createElement('tr');detalhe.className='bpt-combo-detalhe';detalhe.hidden=true;
    const cel=document.createElement('td');cel.colSpan=8;detalhe.append(cel);
    let montado=false;
    btn.addEventListener('click',()=>{
        detalhe.hidden=!detalhe.hidden;btn.setAttribute('aria-expanded',String(!detalhe.hidden));btn.textContent=detalhe.hidden?'Ver licenças':'Ocultar licenças';
        if(detalhe.hidden||montado)return;montado=true;
        const box=document.createElement('div');box.className='bpt-combo-admin-box';cel.append(box);
        const topo=document.createElement('div');topo.className='bpt-combo-admin-tools';const sel=document.createElement('select');sel.setAttribute('aria-label','Filtrar software do combo');sel.add(new Option('Todos os softwares',''));
        const nomes=new Map();itens.forEach(x=>nomes.set(String(x.id_produto??x.produto),x.produto));for(const [k,nome] of nomes)sel.add(new Option(nome,k));
        const link=document.createElement('a');link.href='combos.html';link.className='btn-edit bpt-combo-link';link.textContent='Ir para Combos';topo.append(sel,link);box.append(topo);
        const nota=document.createElement('p');nota.className='subinfo-celula';nota.textContent=`${itens.length} de ${todas.length} licenças correspondem aos filtros da página. A gestão é realizada na aba Combos.`;box.append(nota);
        const tabela=document.createElement('table');tabela.className='bpt-combo-admin-table';const head=tabela.createTHead().insertRow();for(const titulo of ['Unidade / ID','Software','Chave de ativação','Acessos','Liberação','Status']){const th=document.createElement('th');th.scope='col';th.textContent=titulo;head.append(th);}
        const body=tabela.createTBody();box.append(tabela);
        const nav=document.createElement('div');nav.className='bpt-combo-admin-tools';const anterior=document.createElement('button'),proximo=document.createElement('button'),info=document.createElement('span');anterior.type=proximo.type='button';anterior.className=proximo.className='btn-edit';anterior.textContent='Anterior';proximo.textContent='Próxima';info.setAttribute('aria-live','polite');nav.append(anterior,info,proximo);box.append(nav);
        let pagina=0; const limite=20;
        function exibir(){const filtradas=sel.value?itens.filter(x=>String(x.id_produto??x.produto)===sel.value):itens;const paginas=Math.max(1,Math.ceil(filtradas.length/limite));pagina=Math.max(0,Math.min(pagina,paginas-1));body.replaceChildren();for(const x of filtradas.slice(pagina*limite,(pagina+1)*limite)){const row=body.insertRow();const campos=[`Unidade ${x.unidade_combo??'—'} • #${x.id_entrega}`,x.produto,x.chave_ativacao||'—',String(x.tentativas_ativacao??0),formatarDataBr(x.data_liberacao),x.status==='ENVIADA_EMAIL'?'Liberada':ROTULOS_STATUS[x.status]||x.status];campos.forEach((v,i)=>{const t=row.insertCell();t.textContent=v;if(i===2)t.className='chave-codigo';});}info.textContent=`Página ${pagina+1} de ${paginas} • ${filtradas.length} registro(s)`;anterior.disabled=pagina===0;proximo.disabled=pagina+1>=paginas;}
        sel.addEventListener('change',()=>{pagina=0;exibir();});anterior.addEventListener('click',()=>{pagina--;exibir();});proximo.addEventListener('click',()=>{pagina++;exibir();});exibir();
    });
    return [tr,detalhe];
}

function mostrarEntregas() {
    listaEntregas.replaceChildren();
    atualizarIndicadores();

    const termo = pesquisa.value.toLowerCase().trim();
    const filtro = filtroStatus.value;

    const encontradas = entregas.filter(entrega => {
        const combinaPesquisa =
            String(entrega.id_entrega).includes(termo) ||
            String(entrega.id_pedido).includes(termo) ||
            (entrega.id_combo != null && (`combo #${entrega.id_combo}`.includes(termo) || String(entrega.id_combo).includes(termo))) ||
            entrega.cliente.toLowerCase().includes(termo) ||
            entrega.produto.toLowerCase().includes(termo) ||
            (entrega.chave_ativacao || "").toLowerCase().includes(termo);

        const combinaStatus = !filtro || entrega.status === filtro;
        return combinaPesquisa && combinaStatus;
    });

    const grupos = new Map(), completos = new Map();
    for (const e of entregas) if(e.id_combo != null){ const k=String(e.id_combo);if(!completos.has(k))completos.set(k,[]);completos.get(k).push(e); }
    for (const e of encontradas) if(e.id_combo != null){const k=String(e.id_combo);if(!grupos.has(k))grupos.set(k,[]);grupos.get(k).push(e);}
    const comuns=encontradas.filter(e=>e.id_combo==null).length;
    contador.textContent = `${comuns+grupos.size} registro(s) exibido(s) • ${grupos.size} combo(s) • ${encontradas.length} entrega(s) correspondente(s).`;

    if (encontradas.length === 0) {
        mostrarMensagemTabela("Nenhuma entrega digital encontrada.");
        return;
    }

    const exibidos=new Set();
    encontradas.forEach(entrega => {
        if(entrega.id_combo != null){ const k=String(entrega.id_combo);if(!exibidos.has(k)){exibidos.add(k);listaEntregas.append(...linhaComboAgrupado(grupos.get(k),completos.get(k)));}return; }
        const linha = document.createElement("tr");

        const tdId = document.createElement("td");
        tdId.textContent = `#${entrega.id_entrega}`;
        linha.appendChild(tdId);

        const tdPedido = document.createElement("td");
        tdPedido.textContent = `#${entrega.id_pedido}`;
        const subPed = document.createElement("span");
        subPed.className = "subinfo-celula";
        subPed.textContent = `Pedido: ${entrega.status_pedido}`;
        tdPedido.appendChild(subPed);
        linha.appendChild(tdPedido);

        const tdCliente = document.createElement("td");
        tdCliente.textContent = entrega.cliente;
        if (entrega.cliente_email) {
            const subEmail = document.createElement("span");
            subEmail.className = "subinfo-celula";
            subEmail.textContent = entrega.cliente_email;
            tdCliente.appendChild(subEmail);
        }
        linha.appendChild(tdCliente);

        const tdProduto = document.createElement("td");
        tdProduto.textContent = entrega.produto;
        linha.appendChild(tdProduto);

        const tdChave = document.createElement("td");
        const spanChave = document.createElement("span");
        spanChave.className = "chave-codigo";
        spanChave.textContent = entrega.chave_ativacao;
        const subTel = document.createElement("span");
        subTel.className = "subinfo-celula";
        const respTexto = entrega.responsavel ? ` · Resp.: ${entrega.responsavel}` : "";
        subTel.textContent = `Ativações (MongoDB): ${entrega.tentativas_ativacao}${respTexto}`;
        tdChave.append(spanChave, subTel);
        linha.appendChild(tdChave);

        const tdData = document.createElement("td");
        tdData.textContent = formatarDataBr(entrega.data_liberacao);
        if (entrega.data_expiracao) {
            const subExp = document.createElement("span");
            subExp.className = "subinfo-celula";
            subExp.textContent = `Expira: ${formatarDataBr(entrega.data_expiracao)}`;
            tdData.appendChild(subExp);
        }
        linha.appendChild(tdData);

        const tdStatus = document.createElement("td");
        const etiqueta = document.createElement("span");
        etiqueta.className = `status ${CLASSES_STATUS[entrega.status] || "aguardando"}`;
        etiqueta.textContent = ROTULOS_STATUS[entrega.status] || entrega.status;
        tdStatus.appendChild(etiqueta);
        linha.appendChild(tdStatus);

        const tdAcoes = document.createElement("td");
        const wrapAcoes = document.createElement("div");
        wrapAcoes.className = "acoes-entrega";

        const pedidoPago = entrega.status_pedido === "PAGO" || entrega.status_pedido === "CONCLUIDO";
        // ETAPA 4.8 — os combos são geridos em lote, não individualmente.
        if (entrega.id_combo) {
            const link = document.createElement('a');link.href='combos.html';
            link.textContent=`Combo #${entrega.id_combo} • Unidade ${entrega.unidade_combo}`;
            wrapAcoes.appendChild(link);
        }
        if (!entrega.id_combo && entrega.status === "AGUARDANDO_LIBERACAO") {
            const btnLiberar = document.createElement("button");
            btnLiberar.type = "button";
            btnLiberar.className = "btn-liberar";
            btnLiberar.textContent = "Liberar";
            btnLiberar.dataset.action = "liberar";
            btnLiberar.dataset.id = entrega.id_entrega;
            btnLiberar.disabled = !pedidoPago;
            if (!pedidoPago) {
                btnLiberar.title = `Pedido está ${entrega.status_pedido}. Confirme o pagamento primeiro.`;
            }
            wrapAcoes.appendChild(btnLiberar);
        }

        const btnEditar = document.createElement("button");
        btnEditar.type = "button";
        btnEditar.className = "btn-edit";
        btnEditar.textContent = "Detalhes";
        btnEditar.dataset.action = "detalhes";
        btnEditar.dataset.id = entrega.id_entrega;
        if (!entrega.id_combo) wrapAcoes.appendChild(btnEditar);

        tdAcoes.appendChild(wrapAcoes);
        linha.appendChild(tdAcoes);

        listaEntregas.appendChild(linha);
    });
}

async function requisitar(url, opcoes = {}) {
    const resposta = await fetch(url, {
        credentials: "include",
        cache: "no-store",
        ...opcoes
    });

    if (resposta.status === 401) {
        window.location.replace("login.html");
        throw new Error("Sessão expirada. Faça login novamente.");
    }

    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) {
        throw new Error(dados.erro || "Não foi possível concluir a operação.");
    }
    return dados;
}

async function carregarEntregas() {
    contador.textContent = "Carregando entregas...";
    mostrarMensagemTabela("Carregando entregas digitais do Supabase e MongoDB Atlas...");

    try {
        const dados = await requisitar(API_ENTREGAS);
        entregas = dados.entregas || [];
        responsaveis = dados.responsaveis || [];
        usuarioAtual = dados.usuario_atual || "";
        mostrarEntregas();
    } catch (erro) {
        console.error("Erro ao carregar entregas:", erro);
        contador.textContent = "Falha ao carregar entregas.";
        mostrarMensagemTabela(erro.message);
    }
}

function abrirModalEntrega(entrega) {
    entregaSelecionada = entrega;

    document.getElementById("tituloModal").textContent = `Entrega Digital #${entrega.id_entrega}`;
    document.getElementById("infoPedido").textContent =
        `#${entrega.id_pedido} (${entrega.status_pedido})`;
    document.getElementById("infoCliente").textContent =
        entrega.cliente_email ? `${entrega.cliente} (${entrega.cliente_email})` : entrega.cliente;
    document.getElementById("infoSoftware").textContent = entrega.produto;
    document.getElementById("infoTelemetria").textContent =
        `${entrega.tentativas_ativacao} tentativa(s) de ativação registrada(s)`;

    campoChave.value = entrega.chave_ativacao || "";
    campoLink.value = entrega.link_download || "";
    campoDataLiberacao.value = entrega.data_liberacao ? String(entrega.data_liberacao).slice(0, 10) : "";
    campoDataExpiracao.value = entrega.data_expiracao ? String(entrega.data_expiracao).slice(0, 10) : "";
    popularResponsaveis(entrega.responsavel);
    campoStatus.value = entrega.status;

    modal.style.display = "flex";
}

function fecharModal() {
    modal.style.display = "none";
    entregaSelecionada = null;
}

async function liberarRapido(entrega, botao) {
    if (!await BPTAvisos.confirmar(`Liberar agora a licença "${entrega.produto}" do pedido #${entrega.id_pedido} para ${entrega.cliente}?`)) {
        return;
    }

    botao.disabled = true;
    botao.textContent = "Liberando...";

    try {
        const dados = await requisitar(`${API_ENTREGAS}/${entrega.id_entrega}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                status: "ENVIADA_EMAIL",
                responsavel: usuarioAtual
            })
        });
        await carregarEntregas();
        BPTAvisos.exibir(dados.mensagem || "Licença liberada com sucesso!", "sucesso");
    } catch (erro) {
        console.error("Erro ao liberar entrega:", erro);
        BPTAvisos.exibir(erro.message, "erro");
        await carregarEntregas();
    }
}

listaEntregas.addEventListener("click", function (event) {
    const botao = event.target.closest("button[data-action]");
    if (!botao || botao.disabled) return;

    const id = Number(botao.dataset.id);
    const entrega = entregas.find(e => e.id_entrega === id);
    if (!entrega) return;

    if (botao.dataset.action === "liberar") {
        liberarRapido(entrega, botao);
    } else if (botao.dataset.action === "detalhes") {
        abrirModalEntrega(entrega);
    }
});

document.getElementById("fecharModal").addEventListener("click", fecharModal);
document.getElementById("cancelar").addEventListener("click", fecharModal);

modal.addEventListener("click", function (event) {
    if (event.target === modal) fecharModal();
});

document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && modal.style.display === "flex") fecharModal();
});

formulario.addEventListener("submit", async function (event) {
    event.preventDefault();
    if (!entregaSelecionada) return;

    const dataLib = campoDataLiberacao.value || null;
    const dataExp = campoDataExpiracao.value || null;

    if (dataExp && dataLib && dataExp < dataLib) {
        BPTAvisos.exibir("A data de expiração não pode ser anterior à data de liberação.", "atencao");
        return;
    }

    const payload = {
        chave_ativacao: campoChave.value.trim(),
        link_download: campoLink.value.trim(),
        data_liberacao: dataLib,
        data_expiracao: dataExp,
        responsavel: campoResponsavel.value,
        status: campoStatus.value
    };

    botaoSalvar.disabled = true;
    botaoSalvar.textContent = "Salvando...";

    try {
        const dados = await requisitar(`${API_ENTREGAS}/${entregaSelecionada.id_entrega}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        fecharModal();
        await carregarEntregas();
        BPTAvisos.exibir(dados.mensagem || "Entrega atualizada com sucesso!", "sucesso");
    } catch (erro) {
        console.error("Erro ao atualizar entrega:", erro);
        BPTAvisos.exibir(erro.message, "erro");
    } finally {
        botaoSalvar.disabled = false;
        botaoSalvar.textContent = "Salvar alterações";
    }
});

pesquisa.addEventListener("input", mostrarEntregas);
filtroStatus.addEventListener("change", mostrarEntregas);

carregarEntregas();