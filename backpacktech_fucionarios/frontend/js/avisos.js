(() => {
    'use strict';
    const area = document.currentScript?.dataset.bptArea || 'site';
    const chave = `bpt-aviso-pendente-${area}`;
    const estilos = {
        erro: { titulo: 'Não foi possível', simbolo: '×' },
        sucesso: { titulo: 'Tudo certo!', simbolo: '✓' },
        atencao: { titulo: 'Atenção', simbolo: '!' },
        info: { titulo: 'Informação', simbolo: 'i' }
    };
    function elemento(tag, classe, texto) {
        const el = document.createElement(tag);
        if (classe) el.className = classe;
        if (texto !== undefined) el.textContent = texto;
        return el;
    }
    function exibir(mensagem, tipo = 'info') {
        if (!document.body) {
            document.addEventListener('DOMContentLoaded', () => exibir(mensagem, tipo), { once: true });
            return;
        }
        if (!Object.hasOwn(estilos, tipo)) tipo = 'info';
        const config = estilos[tipo];
        let painel = document.getElementById('bpt-avisos');
        if (!painel) {
            painel = elemento('section', 'bpt-avisos');
            painel.id = 'bpt-avisos';
            painel.setAttribute('aria-label', 'Notificações');
            document.body.append(painel);
        }
        const aviso = elemento('article', `bpt-aviso bpt-${tipo}`);
        const simbolo = elemento('span', 'bpt-aviso-icone', config.simbolo);
        simbolo.setAttribute('aria-hidden', 'true');
        const corpo = elemento('div', 'bpt-aviso-corpo');
        corpo.setAttribute('role', tipo === 'erro' ? 'alert' : 'status');
        corpo.append(elemento('strong', 'bpt-aviso-titulo', config.titulo), elemento('p', 'bpt-aviso-texto', String(mensagem ?? '')));
        const fechar = elemento('button', 'bpt-aviso-fechar', '×');
        fechar.type = 'button';
        fechar.setAttribute('aria-label', 'Fechar notificação');
        let timer;
        const remover = () => { clearTimeout(timer); aviso.remove(); };
        const iniciar = () => { clearTimeout(timer); timer = setTimeout(remover, tipo === 'erro' ? 9000 : 6000); };
        fechar.addEventListener('click', remover);
        aviso.addEventListener('mouseenter', () => clearTimeout(timer));
        aviso.addEventListener('mouseleave', iniciar);
        aviso.addEventListener('focusin', () => clearTimeout(timer));
        aviso.addEventListener('focusout', iniciar);
        aviso.append(simbolo, corpo, fechar);
        painel.append(aviso);
        iniciar();
    }
    function proximaPagina(mensagem, tipo = 'info') {
        try { sessionStorage.setItem(chave, JSON.stringify({ mensagem: String(mensagem ?? ''), tipo })); }
        catch (_) { exibir(mensagem, tipo); }
    }
    function carregarPendente() {
        try {
            const valor = sessionStorage.getItem(chave);
            if (!valor) return;
            sessionStorage.removeItem(chave);
            const dados = JSON.parse(valor);
            exibir(dados.mensagem, dados.tipo);
        } catch (_) { /* armazenamento indisponível */ }
    }
    let confirmacaoAtiva = false;
    function confirmar(mensagem) {
        if (confirmacaoAtiva) return Promise.resolve(false);
        return new Promise(resolve => {
            confirmacaoAtiva = true;
            const focoAnterior = document.activeElement;
            const modal = elemento('dialog', 'bpt-confirmacao');
            modal.setAttribute('aria-labelledby', 'bpt-confirmacao-titulo');
            modal.setAttribute('aria-describedby', 'bpt-confirmacao-texto');
            const icone = elemento('span', 'bpt-confirmacao-icone', '!');
            icone.setAttribute('aria-hidden', 'true');
            const titulo = elemento('h2', '', 'Confirmar ação');
            titulo.id = 'bpt-confirmacao-titulo';
            const texto = elemento('p', '', String(mensagem ?? ''));
            texto.id = 'bpt-confirmacao-texto';
            const acoes = elemento('div', 'bpt-confirmacao-acoes');
            const cancelar = elemento('button', 'bpt-confirmacao-cancelar', 'Voltar');
            const aceitar = elemento('button', 'bpt-confirmacao-aceitar', 'Confirmar');
            cancelar.type = aceitar.type = 'button';
            cancelar.autofocus = true;
            let resultado = false;
            cancelar.addEventListener('click', () => modal.close());
            aceitar.addEventListener('click', () => { resultado = true; modal.close(); });
            modal.addEventListener('cancel', e => { e.preventDefault(); modal.close(); });
            modal.addEventListener('close', () => {
                modal.remove(); confirmacaoAtiva = false;
                if (focoAnterior?.isConnected) focoAnterior.focus();
                resolve(resultado);
            }, { once: true });
            acoes.append(cancelar, aceitar);
            modal.append(icone, titulo, texto, acoes);
            document.body.append(modal);
            try { modal.showModal(); cancelar.focus(); }
            catch (_) { modal.remove(); confirmacaoAtiva = false; exibir('Não foi possível abrir a confirmação. Tente novamente.', 'erro'); resolve(false); }
        });
    }
    window.BPTAvisos = Object.freeze({ exibir, proximaPagina, confirmar });
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', carregarPendente, { once: true });
    else carregarPendente();
})();
