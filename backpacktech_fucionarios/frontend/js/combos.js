(() => {
    'use strict';
    const API = ((window.location.port === "5500" ? "http://127.0.0.1:5001" : "") + "/api/admin/combos");
    const el = id => document.getElementById(id);
    const statusLabels = {AGUARDANDO_ANALISE:'Aguardando análise',APROVADO:'Aprovado',RECUSADO:'Recusado',AGUARDANDO_PAGAMENTO:'Aguardando pagamento',PAGO:'Pago',CONCLUIDO:'Concluído',CANCELADO:'Cancelado'};
    const node = (tag,text,classe) => { const n=document.createElement(tag); if(text!==undefined)n.textContent=text; if(classe)n.className=classe; return n; };
    const inteiro = v => {try{return BigInt(v).toLocaleString('pt-BR');}catch(_){return '—';}};
    // Preserva centavos mesmo para valores acima da precisão de Number.
    function moeda(v){const m=String(v??'').match(/^(\d+)(?:\.(\d{1,2}))?$/);return m?'R$ '+BigInt(m[1]).toLocaleString('pt-BR')+','+(m[2]||'').padEnd(2,'0'):'—';}
    const data = v => {if(!v)return '—';const d=new Date(v);return Number.isNaN(d.getTime())?'—':d.toLocaleString('pt-BR');};
    const cnpj = v => String(v||'').replace(/^(.{2})(.{3})(.{3})(.{4})(.{2})$/,'$1.$2.$3/$4-$5');
    function selo(status){const s=node('span',statusLabels[status]||status,'combo-status');s.dataset.status=status;return s;}
    function aviso(texto){window.BPTAvisos?.exibir(texto,'erro');}
    async function consultar(url,signal){
        const r=await fetch(url,{credentials:'include',cache:'no-store',signal});
        if(r.status===401){window.location.replace('login.html');throw new Error('Sessão expirada.');}
        const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.erro||'Não foi possível consultar os combos.');return d;
    }
    let pagina=1, paginas=1, listaReq, detalheReq, filtros={busca:'',status:''};
    const lista=el('comboLista'), mensagem=el('comboMensagem'), modal=el('comboDetalhes');
    function td(row,valor){const c=node('td');c.append(valor instanceof Node?valor:document.createTextNode(String(valor??'—')));row.append(c);return c;}
    async function carregar(){
        listaReq?.abort(); const req=new AbortController();listaReq=req;
        mensagem.textContent='Carregando solicitações...';lista.replaceChildren();el('comboAnterior').disabled=el('comboProxima').disabled=true;
        try{
            const params=new URLSearchParams({...filtros,pagina:String(pagina)});
            const d=await consultar(API+'?'+params,req.signal);if(req!==listaReq)return;
            const c=d.contagens||{};el('comboTotal').textContent=inteiro(Object.values(c).reduce((a,b)=>a+BigInt(b),0n));el('comboPendente').textContent=inteiro(c.AGUARDANDO_ANALISE||0);el('comboAprovado').textContent=inteiro(c.APROVADO||0);el('comboRecusado').textContent=inteiro(c.RECUSADO||0);
            paginas=Math.max(1,Math.ceil(d.total/d.limite));if(pagina>paginas){pagina=paginas;return carregar();}
            for(const item of d.combos){const row=node('tr');td(row,'#'+item.id_combo);const empresa=node('div',item.razao_social);empresa.append(node('small',cnpj(item.cnpj),'combo-empresa-sub'));td(row,empresa);td(row,data(item.criado_em));td(row,inteiro(item.licencas));td(row,moeda(item.total));td(row,selo(item.status));const b=node('button','Ver detalhes');b.type='button';b.addEventListener('click',()=>detalhar(item.id_combo));td(row,b);lista.append(row);}
            mensagem.textContent=d.total?`${inteiro(d.total)} solicitação(ões) encontrada(s).`:'Nenhuma solicitação encontrada.';el('comboPagina').textContent=`Página ${pagina} de ${paginas}`;el('comboAnterior').disabled=pagina<=1;el('comboProxima').disabled=pagina>=paginas;
        }catch(e){if(e.name==='AbortError'||req!==listaReq)return;mensagem.textContent=e.message;aviso(e.message);}
    }
    function campos(dados){const dl=node('dl');for(const [nome,valor] of dados){const div=node('div');div.append(node('dt',nome),node('dd',valor??'—'));dl.append(div);}return dl;}
    // ETAPA 4.6 — análise com prévia em centavos (o servidor é a autoridade).
    function montarAnalise(c,corpo){
        if(c.status!=='AGUARDANDO_ANALISE')return;
        if(!['ADMINISTRADOR','GERENTE'].includes(window.usuarioSessao?.cargo)){
            corpo.append(node('p','Somente administradores e gerentes podem analisar solicitações.','combo-nota'));return;
        }
        const painel=node('section',undefined,'combo-analise');
        painel.append(node('h3','Análise comercial'),node('p','Confira os dados e o CNPJ da empresa antes de aprovar. O estoque será verificado novamente no servidor.','combo-nota'));
        const campo=(rotulo,controle)=>{const l=node('label',rotulo);l.append(controle);painel.append(l);return controle;};
        const percentual=node('input');percentual.type='number';percentual.min='0';percentual.max='99.99';percentual.step='0.01';percentual.value='0';campo('Desconto sobre o total (%)',percentual);
        const resumo=node('div',undefined,'combo-analise-resumo');painel.append(resumo);
        const obs=node('textarea');obs.maxLength=2000;obs.rows=3;obs.placeholder='Condições da aprovação, visíveis ao cliente';campo('Observações (opcional)',obs);
        const motivo=node('textarea');motivo.maxLength=2000;motivo.rows=3;motivo.placeholder='Obrigatório somente para recusar';campo('Motivo da recusa',motivo);
        const msg=node('p',undefined,'combo-analise-msg');msg.setAttribute('role','status');painel.append(msg);
        const acoes=node('div',undefined,'combo-analise-acoes');const recusar=node('button','Recusar combo','combo-recusar'),aprovar=node('button','Aprovar combo','combo-aprovar');recusar.type=aprovar.type='button';acoes.append(recusar,aprovar);painel.append(acoes);
        const centavos=v=>{const [r,f='']=String(v).split('.');return BigInt(r)*100n+BigInt(f.padEnd(2,'0'));};
        const formatar=v=>moeda(`${v/100n}.${String(v%100n).padStart(2,'0')}`);
        let ocupado=false;
        function previa(){
            const v=percentual.value;let valido=/^[0-9]{1,2}(?:\.[0-9]{1,2})?$/.test(v)&&percentual.validity.valid;
            resumo.replaceChildren();
            if(valido){const bruto=centavos(c.subtotal),p=centavos(v),abatimento=(bruto*p+5000n)/10000n,liquido=bruto-abatimento;valido=liquido>0n;resumo.append(campos([['Subtotal',formatar(bruto)],['Desconto',formatar(abatimento)],['Total final',formatar(liquido)]]));}
            else resumo.append(node('p','Informe um percentual entre 0 e 99,99.'));
            aprovar.disabled=ocupado||!valido;recusar.disabled=ocupado;return valido;
        }
        percentual.addEventListener('input',previa);previa();
        async function analisar(acao){
            if(ocupado)return;
            if(acao==='APROVAR'&&!previa())return;
            if(acao==='RECUSAR'&&!motivo.value.trim()){msg.textContent='Informe o motivo da recusa.';motivo.focus();return;}
            ocupado=true;previa();percentual.disabled=obs.disabled=motivo.disabled=true;
            try{
                const confirmar=await window.BPTAvisos.confirmar(acao==='APROVAR'?`Aprovar o combo #${c.id_combo} com ${percentual.value}% de desconto? Nenhum estoque será reservado nesta etapa.`:`Recusar o combo #${c.id_combo}? O motivo será exibido ao cliente.`);
                if(!confirmar)return;
                msg.textContent='Registrando análise...';
                const r=await fetch(API+'/'+encodeURIComponent(c.id_combo)+'/analise',{method:'PATCH',credentials:'include',headers:{'Content-Type':'application/json'},body:JSON.stringify({acao,percentual_desconto:percentual.value,observacoes:obs.value,motivo_recusa:motivo.value})});
                if(r.status===401){window.location.replace('login.html');return;}
                const d=await r.json();
                if(!r.ok){msg.textContent=d.erro||'Não foi possível analisar o combo.';
                    if(Array.isArray(d.faltas)){const ul=node('ul');for(const f of d.faltas)ul.append(node('li',`${f.nome}: ${inteiro(f.solicitado)} solicitadas, ${inteiro(f.disponivel)} disponíveis${f.ativo?'':' (inativo)'}.`));msg.append(ul);}
                    aviso(d.erro||'Não foi possível analisar o combo.');return;}
                window.BPTAvisos.exibir(d.mensagem,'sucesso');if(!d.auditoria_registrada)window.BPTAvisos.exibir('Análise salva, mas a auditoria NoSQL não foi confirmada.','atencao');
                carregar();if(modal.open)detalhar(c.id_combo);
            }catch(e){msg.textContent='Não foi possível confirmar a análise. Atualize os detalhes antes de repetir.';aviso(msg.textContent);carregar();}
            finally{ocupado=false;percentual.disabled=obs.disabled=motivo.disabled=false;previa();}
        }
        aprovar.addEventListener('click',()=>analisar('APROVAR'));recusar.addEventListener('click',()=>analisar('RECUSAR'));corpo.append(painel);
    }
    // ETAPA 4.8 — geração e liberação empresarial em lotes.
    function montarEntregasCombo(c,corpo){
        if(!['PAGO','CONCLUIDO'].includes(c.status))return;
        const painel=node('section',undefined,'combo-analise');
        painel.append(node('h3','Licenças empresariais'),node('p',`${inteiro(c.licencas_geradas||0)} de ${inteiro(c.itens.reduce((s,i)=>s+BigInt(i.quantidade),0n))} chaves geradas. As chaves são demonstrativas.`, 'combo-nota'));
        if(!['ADMINISTRADOR','GERENTE'].includes(window.usuarioSessao?.cargo)){corpo.append(painel);return;}
        const concluido=c.status==='CONCLUIDO';
        const btn=node('button',concluido?'Sincronizar MongoDB novamente':'Gerar e liberar licenças','combo-aprovar');btn.type='button';
        painel.append(node('p',concluido?'O cliente pode baixar as chaves em CSV.':'Cada lote gera até 1.000 chaves; todas serão liberadas quando a geração estiver completa. O estoque não será reduzido novamente.','combo-nota'),btn);
        const msg=node('p','','combo-nota');msg.setAttribute('role','status');painel.append(msg);
        btn.addEventListener('click',async()=>{
            btn.disabled=true;
            try{
                if(!await window.BPTAvisos.confirmar(concluido?'Sincronizar as licenças já liberadas?':`Gerar e liberar as licenças do combo #${c.id_combo}?`))return;
                msg.textContent='Processando licenças...';
                const r=await fetch(`${API}/${encodeURIComponent(c.id_combo)}/licencas`,{method:'POST',credentials:'include',headers:{'Content-Type':'application/json'},body:JSON.stringify({acao:concluido?'SINCRONIZAR':'LIBERAR'})});
                if(r.status===401){window.location.replace('login.html');return;}
                const d=await r.json();if(!r.ok)throw new Error(d.erro||'Não foi possível gerar as licenças.');
                window.BPTAvisos.exibir(d.mensagem,'sucesso');
                if(d.mongo_sincronizado===false)window.BPTAvisos.exibir('Licenças salvas no Supabase, mas a sincronização MongoDB não foi confirmada.','atencao');
                if(d.auditoria_registrada===false)window.BPTAvisos.exibir('Auditoria NoSQL não confirmada.','atencao');
                carregar();if(modal.open)detalhar(c.id_combo);
            }catch(e){msg.textContent=e.message;aviso(e.message);}
            finally{btn.disabled=false;}
        });corpo.append(painel);
    }
    async function detalhar(id){
        detalheReq?.abort();const req=new AbortController();detalheReq=req;const corpo=el('comboDetalhesCorpo');el('comboDetalhesTitulo').textContent='Combo #'+id;corpo.replaceChildren(node('p','Carregando detalhes...'));if(!modal.open)modal.showModal();
        try{const {combo:c}=await consultar(API+'/'+encodeURIComponent(id),req.signal);if(req!==detalheReq||!modal.open)return;
            corpo.replaceChildren(selo(c.status),node('h3','Dados empresariais'),campos([['Razão social',c.razao_social],['CNPJ',cnpj(c.cnpj)],['Responsável',c.responsavel],['E-mail corporativo',c.email_corporativo],['Telefone',c.telefone],['Data de envio',data(c.criado_em)]]),node('h3','Softwares solicitados'));
            const wrap=node('div',undefined,'table-container'),table=node('table'),head=node('thead'),hr=node('tr'),body=node('tbody');for(const t of ['Software','Quantidade','Preço unitário','Subtotal'])hr.append(node('th',t));head.append(hr);for(const i of c.itens){const tr=node('tr');td(tr,i.nome_produto);td(tr,inteiro(i.quantidade));td(tr,moeda(i.preco_unitario));td(tr,moeda(i.subtotal));body.append(tr);}table.append(head,body);wrap.append(table);corpo.append(wrap,node('h3','Resumo financeiro'),campos([['Total de licenças',inteiro(c.itens.reduce((s,i)=>s+BigInt(i.quantidade),0n))],['Subtotal',moeda(c.subtotal)],['Desconto',`${c.percentual_desconto}% • ${moeda(c.valor_desconto)}`],['Valor final',moeda(c.total)]]));
            if(c.analisado_em||c.observacoes||c.motivo_recusa)corpo.append(node('h3','Análise'),campos([['Responsável pela análise (ID)',c.analisado_por],['Data',data(c.analisado_em)],['Observações',c.observacoes],['Motivo de recusa',c.motivo_recusa]]));
            // ETAPA 4.7 — referência financeira e de pedido.
            if(c.id_pedido)corpo.append(node('p',`Pedido vinculado: #${c.id_pedido}`,'combo-nota'));
            montarEntregasCombo(c,corpo);
            montarAnalise(c,corpo);
        }catch(e){if(e.name==='AbortError'||req!==detalheReq)return;corpo.replaceChildren(node('p',e.message));aviso(e.message);}
    }
    modal.addEventListener('close',()=>detalheReq?.abort());
    function aplicar(){filtros={busca:el('comboBuscaAdmin').value.trim(),status:el('comboStatusAdmin').value};pagina=1;carregar();}
    el('comboFiltros').addEventListener('submit',e=>{e.preventDefault();aplicar();});el('comboStatusAdmin').addEventListener('change',aplicar);el('comboLimpar').addEventListener('click',()=>{el('comboFiltros').reset();aplicar();});el('comboAtualizar').addEventListener('click',carregar);el('comboAnterior').addEventListener('click',()=>{if(pagina>1){pagina--;carregar();}});el('comboProxima').addEventListener('click',()=>{if(pagina<paginas){pagina++;carregar();}});
    if(window.usuarioSessao)carregar();else document.addEventListener('sessaoValidada',carregar,{once:true});
})();
