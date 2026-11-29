(() => {
    'use strict';
    const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:5000" : "";
    const lista = document.getElementById('comboProdutos');
    const status = document.getElementById('comboStatus');
    const qtdTotal = document.getElementById('comboQuantidade');
    const tipos = document.getElementById('comboTipos');
    const total = document.getElementById('comboTotal');
    const brl = new Intl.NumberFormat('pt-BR', {style:'currency', currency:'BRL'});
    const linhas = [];
    function elemento(tag, classe, texto) {
        const el = document.createElement(tag);
        if (classe) el.className = classe;
        if (texto !== undefined) el.textContent = texto;
        return el;
    }
    function recalcular() {
        let unidades = 0n, selecionados = 0, centavos = 0n, valido = true;
        for (const {input, preco} of linhas) {
            const valor = input.value;
            const ok = (valor === '' && !input.validity.badInput) || (/^\d+$/.test(valor) && input.validity.valid);
            input.setAttribute('aria-invalid', String(!ok));
            if (!ok) { valido = false; continue; }
            const quantidade = BigInt(valor || '0');
            if (quantidade > 9223372036854775807n) { valido=false; input.setAttribute('aria-invalid','true'); continue; }
            unidades += quantidade;
            if (quantidade > 0n) selecionados++;
            centavos += quantidade * preco;
        }
        if (centavos > 999999999999999999n) valido=false;
        qtdTotal.textContent = valido ? unidades.toLocaleString('pt-BR') : '—';
        tipos.textContent = valido ? String(selecionados) : '—';
        total.textContent = valido ? `${brl.format(centavos / 100n).replace(/,00$/, '')},${String(centavos % 100n).padStart(2,'0')}` : '—';
        document.getElementById('comboErroQuantidade').hidden = valido;
        continuar.disabled = !valido || unidades === 0n;
        invalidarEmpresa();
    }
    function adicionarProduto(produto) {
        const id = Number(produto.id);
        const precoTexto = String(produto.preco);
        if (!Number.isSafeInteger(id) || id <= 0 || !/^\d+(?:\.\d{1,2})?$/.test(precoTexto)) return;
        const [reais, fracao = ''] = precoTexto.split('.');
        const preco = BigInt(reais) * 100n + BigInt(fracao.padEnd(2,'0'));
        if (preco <= 0n) return;
        const linha = elemento('article','combo-product');
        const reserva = () => elemento('div','combo-image','ESD');
        let imagem = reserva();
        if (produto.tem_imagem) {
            imagem = elemento('img','combo-image');
            imagem.src = `${API_BASE}/api/produtos/${id}/imagem`;
            imagem.alt = String(produto.nome || 'Software');
            imagem.loading = 'lazy';
            imagem.addEventListener('error', () => imagem.replaceWith(reserva()), {once:true});
        }
        const info = elemento('div');
        info.append(elemento('h4','',String(produto.nome || 'Software')), elemento('p','',String(produto.categoria_nome || 'Licença digital')),
            elemento('p','combo-price',`${brl.format(preco / 100n).replace(/,00$/, '')},${String(preco % 100n).padStart(2,'0')} / un.`));
        const label = elemento('label','combo-qty','Quantidade');
        const input = elemento('input');
        input.type = 'number'; input.min = '0'; input.step = '1'; input.value = '0'; input.inputMode = 'numeric';
        input.setAttribute('aria-label',`Quantidade de ${produto.nome}`);
        input.addEventListener('input', recalcular);
        label.append(input); linha.append(imagem,info,label); lista.append(linha);
        linhas.push({input,preco,id,linha,nome:String(produto.nome || 'Software'),categoria:String(produto.categoria_nome || 'Utilitários')});
    }
    async function carregar() {
        try {
            const resposta = await fetch(`${API_BASE}/api/produtos`, {credentials:'include',cache:'no-store'});
            if (resposta.status === 401) {
                status.textContent = 'Entre na sua conta para visualizar os produtos e simular o combo. ';
                const link = elemento('a','','Entrar na conta'); link.href = 'login.html?voltar=combos.html'; status.append(link); return;
            }
            if (!resposta.ok) throw new Error('Falha no catálogo');
            const dados = await resposta.json();
            if (!Array.isArray(dados.produtos)) throw new Error('Catálogo inválido');
            dados.produtos.forEach(adicionarProduto);
            categorias();
            status.textContent = linhas.length ? 'Escolha as quantidades desejadas. A disponibilidade será analisada pela equipe.' : 'Nenhum software disponível no catálogo.';
            recalcular();
        } catch (erro) {
            status.textContent = 'Não foi possível carregar o catálogo. Confira a conexão e atualize a página.';
            window.BPTAvisos?.exibir('Não foi possível carregar os produtos para o combo.', 'erro');
        }
    }
    // ETAPA 4.3 — identificação empresarial (sem envio de pedido)
    const continuar = document.getElementById('comboContinuar');
    const empresa = document.getElementById('comboEmpresa');
    const formulario = document.getElementById('comboEmpresaForm');
    const feedback = document.getElementById('comboEmpresaFeedback');
    const pronto = document.getElementById('comboEmpresaPronto');
    const validar = document.getElementById('comboValidar');
    let revisao = 0;
    function invalidarEmpresa() {
        revisao++;
        pronto.hidden = true;
        feedback.textContent = '';
        delete feedback.dataset.tipo;
    }
    function informarEmpresa(mensagem, tipo) {
        feedback.textContent = mensagem;
        feedback.dataset.tipo = tipo;
        window.BPTAvisos?.exibir(mensagem, tipo);
    }
    continuar.addEventListener('click', () => {
        if (continuar.disabled) return;
        empresa.hidden = false;
        continuar.setAttribute('aria-expanded','true');
        document.getElementById('comboEmpresaTitulo').focus();
        empresa.scrollIntoView({block:'start',behavior:'smooth'});
    });
    document.getElementById('comboVoltar').addEventListener('click', () => {
        empresa.hidden = true;
        continuar.setAttribute('aria-expanded','false');
        document.getElementById('montar-combo').scrollIntoView({block:'start',behavior:'smooth'});
        if (!continuar.disabled) continuar.focus();
    });
    formulario.addEventListener('input', invalidarEmpresa);
    formulario.addEventListener('submit', async (evento) => {
        evento.preventDefault();
        if (validar.disabled || enviando || envioIncerto) return;
        invalidarEmpresa();
        if (continuar.disabled) {
            informarEmpresa('Selecione pelo menos um software com quantidade válida.', 'erro'); return;
        }
        const campos = Array.from(formulario.querySelectorAll('input'));
        const invalido = campos.find(campo => !campo.value.trim() || !campo.checkValidity());
        if (invalido) {
            invalido.focus(); informarEmpresa('Preencha todos os dados da empresa corretamente.', 'erro'); return;
        }
        const atual = revisao;
        validar.disabled = true;
        try {
            const resposta = await fetch(`${API_BASE}/api/combos/validar-empresa`, {
                method:'POST', credentials:'include', headers:{'Content-Type':'application/json'},
                body:JSON.stringify(Object.fromEntries(new FormData(formulario)))
            });
            if (atual !== revisao) return;
            if (resposta.status === 401) {
                informarEmpresa('Sua sessão expirou. Entre novamente para continuar.', 'erro'); return;
            }
            const dados = await resposta.json();
            if (!resposta.ok || dados.valido !== true) {
                informarEmpresa(dados.erro || 'Não foi possível validar os dados.', 'erro'); return;
            }
            pronto.hidden = false;
            informarEmpresa('Dados da empresa validados com sucesso!', 'sucesso');
        } catch (erro) {
            if (atual === revisao) informarEmpresa('Falha na conexão. Tente novamente.', 'erro');
        } finally { validar.disabled = false; }
    });
    // ETAPA 4.4 — filtros e envio empresarial
    const busca = document.getElementById('comboBusca');
    const categoria = document.getElementById('comboCategoria');
    const contagem = document.getElementById('comboContagem');
    const enviar = document.getElementById('comboEnviar');
    const historico = document.getElementById('comboHistorico');
    const resultado = document.getElementById('comboResultado');
    const normalizar = v => String(v).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
    let enviando = false;
    let envioIncerto = false;
    function filtrar() {
        let encontrados = 0;
        for (const item of linhas) {
            const visivel = normalizar(item.nome).includes(normalizar(busca.value)) &&
                (!categoria.value || item.categoria === categoria.value);
            item.linha.hidden = !visivel;
            if (visivel) encontrados++;
        }
        contagem.textContent = encontrados ? `${encontrados} de ${linhas.length} softwares` : 'Nenhum software encontrado.';
    }
    function categorias() {
        const nomes = [...new Set(linhas.map(item=>item.categoria))].sort((a,b)=>a.localeCompare(b,'pt-BR'));
        for (const nome of nomes) { const opcao = elemento('option','',nome); opcao.value = nome; categoria.append(opcao); }
        filtrar();
    }
    busca.addEventListener('input',filtrar);
    categoria.addEventListener('change',filtrar);
    document.getElementById('comboLimpar').addEventListener('click',()=>{busca.value='';categoria.value='';filtrar();});
    const moedaServidor = valor => {
        const [reais, fracao=''] = String(valor).split('.');
        return `R$ ${BigInt(reais).toLocaleString('pt-BR')},${fracao.padEnd(2,'0')}`;
    };
    // ETAPA 4.7 — checkout empresarial separado do carrinho convencional.
    function montarPagamentoCombo(c, linha) {
        if (!['APROVADO','AGUARDANDO_PAGAMENTO'].includes(c.status)) return;
        const area=elemento('div','combo-pagamento');
        const pendente=c.status==='AGUARDANDO_PAGAMENTO';
        area.append(elemento('h4','',pendente?'Pagamento pendente':'Finalizar compra empresarial'),
            elemento('p','',`Valor aprovado: ${moedaServidor(c.total)}. Pagamento demonstrativo, sem cobrança real.`));
        if(pendente) area.append(elemento('p','','Estoque reservado. Confirme o pagamento ou cancele para devolver as licenças ao estoque.'));
        else area.append(elemento('p','','A disponibilidade será conferida novamente antes da reserva de estoque.'));
        const label=elemento('label','','Forma de pagamento');
        const select=elemento('select');select.setAttribute('aria-label','Forma de pagamento');
        for(const [v,t] of [['PIX','PIX'],['CARTAO_CREDITO','Cartão de crédito'],['CARTAO_DEBITO','Cartão de débito']]){
            const opt=elemento('option','',t);opt.value=v;select.append(opt);
        }
        if(c.metodo_pagamento) select.value=c.metodo_pagamento;
        label.append(select);area.append(label);
        const acoes=elemento('div','combo-pagamento-acoes');
        const btns=[];let ocupado=false;
        function botao(texto,acao,classe){
            const b=elemento('button',classe,texto);b.type='button';btns.push(b);acoes.append(b);
            b.addEventListener('click',async()=>{
                if(ocupado)return;ocupado=true;btns.forEach(x=>x.disabled=true);select.disabled=true;
                try{
                    const mensagem=acao==='CANCELAR'?`Cancelar o combo #${c.id_combo}? ${pendente?'O estoque reservado será devolvido.':''}`:
                        acao==='CONFIRMAR'?`Confirmar pagamento SIMULADO de ${moedaServidor(c.total)} para o combo #${c.id_combo}? Nenhuma cobrança real será feita.`:
                        `Registrar pedido pendente de ${moedaServidor(c.total)}? O estoque ficará reservado até confirmar ou cancelar.`;
                    if(!await window.BPTAvisos.confirmar(mensagem))return;
                    const r=await fetch(`${API_BASE}/api/combos/${encodeURIComponent(c.id_combo)}/pagamento`,{
                        method:'POST',credentials:'include',headers:{'Content-Type':'application/json'},
                        body:JSON.stringify({acao,metodo_pagamento:select.value})});
                    const d=await r.json();
                    if(!r.ok){window.BPTAvisos.exibir(d.erro||'Operação não concluída.','erro');await consultarSolicitacoes();return;}
                    window.BPTAvisos.exibir(d.mensagem,'sucesso');
                    if(!d.auditoria_registrada)window.BPTAvisos.exibir('Compra salva; auditoria NoSQL não confirmada.','atencao');
                    await consultarSolicitacoes();
                }catch(e){window.BPTAvisos.exibir('Não foi possível confirmar a operação. Atualize suas solicitações antes de repetir.','erro');await consultarSolicitacoes();}
                finally{ocupado=false;btns.forEach(x=>x.disabled=false);select.disabled=false;}
            });
        }
        botao('Confirmar pagamento simulado','CONFIRMAR','combo-pagar');
        if(!pendente)botao('Registrar como pendente','REGISTRAR_PENDENTE','combo-pendente');
        botao('Cancelar combo','CANCELAR','combo-cancelar');
        area.append(acoes);linha.append(area);
    }
    async function consultarSolicitacoes() {
        historico.replaceChildren(elemento('p','','Carregando solicitações...'));
        try {
            const res = await fetch(`${API_BASE}/api/combos`,{credentials:'include',cache:'no-store'});
            if (!res.ok) throw new Error('Consulta indisponível');
            const dados = await res.json();
            historico.replaceChildren();
            if (!dados.combos.length) historico.append(elemento('p','','Nenhuma solicitação registrada.'));
            for (const c of dados.combos) {
                const linha = elemento('article','combo-historico-item');
                linha.append(elemento('strong','',`Combo #${c.id_combo} — ${c.razao_social}`),
                    elemento('p','',`${String(c.status).replaceAll('_',' ')} • ${moedaServidor(c.total)}`));
                // ETAPA 4.6 — exibe o resultado da análise, sem liberar pagamento ainda.
                if(c.status==='APROVADO'||c.status==='AGUARDANDO_PAGAMENTO'||c.status==='PAGO'||c.status==='CONCLUIDO'){
                    linha.append(elemento('p','',`Subtotal: ${moedaServidor(c.subtotal)} • Desconto: ${String(c.percentual_desconto).replace('.',',')}% (${moedaServidor(c.valor_desconto)}) • Total final: ${moedaServidor(c.total)}`));
                    if(c.status==='PAGO')linha.append(elemento('p','','Pagamento simulado confirmado. Aguardando liberação das licenças em volume.'));
                }
                if(c.status==='RECUSADO')linha.append(elemento('p','',`Motivo da recusa: ${c.motivo_recusa||'Não informado'}`));
                if(c.observacoes)linha.append(elemento('p','',`Observações da equipe: ${c.observacoes}`));
                if(c.id_pedido)linha.append(elemento('p','',`Pedido vinculado: #${c.id_pedido}${c.metodo_pagamento?' • '+c.metodo_pagamento.replaceAll('_',' '):''}`));
                // ETAPA 4.8 — exportação somente após a liberação.
                if(c.status==='CONCLUIDO'){
                    linha.append(elemento('p','','Licenças demonstrativas disponíveis em Minha Conta.'));
                    const link=elemento('a','combo-download-licencas','Baixar lista de licenças (CSV)');
                    link.href=`${API_BASE}/api/combos/${encodeURIComponent(c.id_combo)}/licencas.csv`;
                    link.style.cssText='display:inline-block;color:#93c5fd;font-weight:600;margin:8px 0';linha.append(link);
                }
                montarPagamentoCombo(c,linha);
                historico.append(linha);
            }
            return true;
        } catch (e) {
            historico.replaceChildren(elemento('p','','Não foi possível consultar suas solicitações. Tente atualizar.'));
            return false;
        }
    }
    document.getElementById('comboAtualizar').addEventListener('click',consultarSolicitacoes);
    enviar.addEventListener('click', async () => {
        if (enviando || envioIncerto || pronto.hidden || continuar.disabled) return;
        const itens = linhas.filter(item=>BigInt(item.input.value||'0')>0n).map(item=>({id_produto:item.id,quantidade:BigInt(item.input.value).toString()}));
        const dados = {empresa:Object.fromEntries(new FormData(formulario)),itens};
        enviando=true; enviar.disabled=true; validar.disabled=true;
        const controles = [...formulario.querySelectorAll('input'),...linhas.map(i=>i.input)];
        controles.forEach(c=>c.disabled=true);
        enviar.textContent='Enviando...';
        try {
            const res = await fetch(`${API_BASE}/api/combos`,{method:'POST',credentials:'include',headers:{'Content-Type':'application/json'},body:JSON.stringify(dados)});
            const retorno = await res.json();
            if (!res.ok) {
                if (res.status >= 500) throw new Error('Envio não confirmado');
                informarEmpresa(retorno.erro || 'Não foi possível enviar a solicitação.','erro');
                return;
            }
            if (!retorno.id_combo) throw new Error('Envio não confirmado');
            resultado.hidden=false;
            resultado.textContent=`Solicitação #${retorno.id_combo} enviada! Valor registrado: ${moedaServidor(retorno.total)}. Aguardando análise. Nenhuma cobrança foi realizada.`;
            linhas.forEach(i=>i.input.value='0');
            formulario.reset(); recalcular();
            informarEmpresa(`Solicitação #${retorno.id_combo} enviada com sucesso!`,'sucesso');
            consultarSolicitacoes();
        } catch (e) {
            envioIncerto=true;
            pronto.hidden=true;
            resultado.hidden=false;
            resultado.textContent='Não foi possível confirmar o envio. Consulte suas solicitações abaixo antes de recarregar a página e tentar novamente.';
            informarEmpresa('Envio não confirmado. Confira suas solicitações antes de reenviar.','erro');
            consultarSolicitacoes();
        } finally {
            enviando=false; enviar.disabled=envioIncerto; validar.disabled=envioIncerto;
            controles.forEach(c=>c.disabled=false);
            enviar.textContent='Enviar solicitação para análise';
        }
    });
    carregar();
    consultarSolicitacoes();
})();
