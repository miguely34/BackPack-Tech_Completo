import re
import secrets
import unicodedata
from datetime import datetime, timezone
from decimal import Decimal

from flask import Blueprint, request, jsonify, session, current_app, Response
from psycopg2.errors import UniqueViolation
from werkzeug.security import generate_password_hash, check_password_hash

from database.database_clientes import (
    get_db_cursor,
    limpar_apenas_numeros,
    buscar_ficha_tecnica_nosql,
    sincronizar_venda_com_mongodb,
    buscar_telemetria_licencas_nosql,
    registrar_telemetria_licenca_nosql,
    registrar_auditoria_nosql
)

clientes_bp = Blueprint("clientes", __name__)


def _montar_ator_cliente(cpf=None, nome=None, email=None) -> dict:
    return {
        "tipo": "CLIENTE",
        "id": str(cpf or session.get("cliente_cpf") or ""),
        "nome": nome or "",
        "email": email or "",
        "ip": request.headers.get("X-Forwarded-For", request.remote_addr),
        "user_agent": str(request.headers.get("User-Agent", ""))[:180]
    }


def _rota_atual() -> str:
    return f"{request.method} {request.path}"


def cpf_valido(cpf):
    cpf = limpar_apenas_numeros(cpf)

    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False

    soma = sum(int(cpf[i]) * (10 - i) for i in range(9))
    digito1 = (soma * 10 % 11) % 10

    soma = sum(int(cpf[i]) * (10 - i) for i in range(10))
    digito2 = (soma * 10 % 11) % 10

    return cpf[-2:] == f"{digito1}{digito2}"


def gerar_slug_categoria(nome_categoria: str) -> str:
    """
    Mapeia o nome da categoria cadastrada no Supabase para os slugs
    usados no <select id="filtroCategoria"> de produtos.html.
    """
    if not nome_categoria:
        return "utilitarios"

    texto = unicodedata.normalize("NFKD", str(nome_categoria))
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower().strip()

    if "windows" in texto or "sistema" in texto or "operacional" in texto:
        return "windows"
    if "antivirus" in texto or "seguranca" in texto:
        return "antivirus"
    if "produtividade" in texto or "office" in texto or "escritorio" in texto:
        return "produtividade"
    if "design" in texto or "edicao" in texto or "adobe" in texto:
        return "design"
    if "engenharia" in texto or "cad" in texto or "3d" in texto:
        return "engenharia"
    return "utilitarios"


def normalizar_metodo_pagamento(valor: str) -> str:
    """Converte o valor vindo do checkout/histórico para o CHECK real de public.pagamento."""
    chave = str(valor or "").strip().upper()
    mapa = {
        "PIX": "PIX",
        "CARTAO": "CARTAO_CREDITO",
        "CARTAO_CREDITO": "CARTAO_CREDITO",
        "CREDITO": "CARTAO_CREDITO",
        "CARTAO_DEBITO": "CARTAO_DEBITO",
        "DEBITO": "CARTAO_DEBITO"
    }
    return mapa.get(chave, "")


def gerar_chave_esd(id_pedido: int, id_produto: int) -> str:
    """Gera uma chave digital única no padrão BackPack Tech ESD."""
    bloco1 = secrets.token_hex(2).upper()
    bloco2 = secrets.token_hex(2).upper()
    bloco3 = secrets.token_hex(2).upper()
    return f"BPT-{id_pedido:04d}-{id_produto:02d}-{bloco1}-{bloco2}-{bloco3}"


# ========================================
# CADASTRO DE CLIENTES — BACKPACK TECH
# ========================================

@clientes_bp.route("/api/clientes", methods=["POST"])
def cadastrar_cliente():
    dados = request.get_json(silent=True) or {}

    nome = str(dados.get("nome", "")).strip()
    cpf = limpar_apenas_numeros(dados.get("cpf"))
    email = str(dados.get("email", "")).strip().lower()
    telefone = limpar_apenas_numeros(dados.get("telefone"))
    senha = str(dados.get("senha", ""))

    if not all([nome, cpf, email, telefone, senha]):
        return jsonify({"erro": "Preencha todos os campos."}), 400

    if not cpf_valido(cpf):
        return jsonify({"erro": "CPF inválido."}), 400

    if len(nome) > 255 or len(email) > 254:
        return jsonify({"erro": "Nome ou e-mail muito longo."}), 400

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify({"erro": "E-mail inválido."}), 400

    if len(telefone) < 10 or len(telefone) > 13:
        return jsonify({"erro": "Telefone inválido."}), 400

    if len(senha) < 8:
        return jsonify({"erro": "A senha precisa ter pelo menos 8 caracteres."}), 400

    senha_hash = generate_password_hash(senha)

    try:
        with get_db_cursor(commit=True) as cur:
            cur.execute("""
                SELECT cpf_cliente
                FROM public.cliente
                WHERE cpf_cliente = %s
                   OR LOWER(email) = LOWER(%s)
                LIMIT 1;
            """, (cpf, email))

            if cur.fetchone():
                return jsonify({"erro": "CPF ou e-mail já cadastrado."}), 409

            cur.execute("""
                INSERT INTO public.cliente
                    (cpf_cliente, nome, email, senha, telefone)
                VALUES (%s, %s, %s, %s, %s);
            """, (cpf, nome, email, senha_hash, telefone))

        registrar_auditoria_nosql(
            entidade_sql="cliente",
            operacao="INSERT",
            id_registro=cpf,
            ator=_montar_ator_cliente(cpf=cpf, nome=nome, email=email),
            depois={"cpf_cliente": cpf, "nome": nome, "email": email, "telefone": telefone},
            rota_api=_rota_atual(),
            resumo=f"Novo cliente cadastrado na loja: {nome} ({email})"
        )

        return jsonify({
            "sucesso": True,
            "mensagem": "Cliente cadastrado com sucesso!"
        }), 201

    except UniqueViolation:
        return jsonify({"erro": "CPF ou e-mail já cadastrado."}), 409

    except Exception:
        current_app.logger.exception("Erro ao cadastrar cliente")
        return jsonify({"erro": "Não foi possível realizar o cadastro."}), 500


# ========================================
# LOGIN DE CLIENTES — BACKPACK TECH
# ========================================

@clientes_bp.route("/api/login", methods=["POST"])
def login_cliente():
    dados = request.get_json(silent=True) or {}

    email = str(dados.get("email") or "").strip().lower()
    senha = dados.get("senha")

    if not email or not isinstance(senha, str) or not senha:
        return jsonify({"erro": "Informe o e-mail e a senha."}), 400

    try:
        with get_db_cursor() as cursor:
            cursor.execute("""
                SELECT cpf_cliente, nome, email, senha
                FROM public.cliente
                WHERE LOWER(email) = %s
                LIMIT 1
            """, (email,))
            cliente = cursor.fetchone()

        if not cliente or not check_password_hash(cliente["senha"], senha):
            registrar_auditoria_nosql(
                entidade_sql="cliente",
                operacao="LOGIN_FALHA",
                id_registro=email,
                ator=_montar_ator_cliente(email=email),
                rota_api=_rota_atual(),
                resumo=f"Tentativa de login com falha na loja para o e-mail {email}"
            )
            return jsonify({"erro": "E-mail ou senha incorretos."}), 401

        session.clear()
        session["cliente_cpf"] = cliente["cpf_cliente"]
        session.permanent = False

        registrar_auditoria_nosql(
            entidade_sql="cliente",
            operacao="LOGIN_SUCESSO",
            id_registro=cliente["cpf_cliente"],
            ator=_montar_ator_cliente(
                cpf=cliente["cpf_cliente"],
                nome=cliente["nome"],
                email=cliente["email"]
            ),
            rota_api=_rota_atual(),
            resumo=f"Cliente {cliente['nome']} autenticou na loja"
        )

        return jsonify({
            "mensagem": "Credenciais verificadas com sucesso!",
            "cliente": {
                "cpf": cliente["cpf_cliente"],
                "nome": cliente["nome"],
                "email": cliente["email"]
            }
        }), 200

    except Exception:
        current_app.logger.exception("Erro ao verificar login")
        return jsonify({"erro": "Não foi possível verificar o login."}), 500


# ========================================
# MINHA CONTA — BACKPACK TECH
# ========================================

@clientes_bp.route("/api/minha-conta", methods=["GET", "PUT"])
def minha_conta():
    cpf = session.get("cliente_cpf")

    if not cpf:
        return jsonify({"erro": "Faça login para acessar sua conta."}), 401

    try:
        if request.method == "PUT":
            dados = request.get_json(silent=True) or {}

            nome = str(dados.get("nome") or "").strip()
            email = str(dados.get("email") or "").strip().lower()
            telefone = limpar_apenas_numeros(dados.get("telefone"))

            if not nome or not email:
                return jsonify({"erro": "Nome e e-mail são obrigatórios."}), 400

            if len(nome) > 255 or len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                return jsonify({"erro": "Informe nome e e-mail válidos."}), 400

            if telefone and not (10 <= len(telefone) <= 13):
                return jsonify({"erro": "Telefone inválido (informe de 10 a 13 dígitos)."}), 400

            antes = None
            with get_db_cursor(commit=True) as cursor:
                cursor.execute("""
                    SELECT cpf_cliente, nome, email, COALESCE(telefone, '') AS telefone
                    FROM public.cliente
                    WHERE cpf_cliente = %s
                """, (cpf,))
                registro_anterior = cursor.fetchone()
                if registro_anterior:
                    antes = dict(registro_anterior)

                cursor.execute("""
                    UPDATE public.cliente
                    SET nome = %s, email = %s, telefone = %s
                    WHERE cpf_cliente = %s
                    RETURNING cpf_cliente, nome, email, COALESCE(telefone, '') AS telefone
                """, (nome, email, telefone, cpf))
                cliente = cursor.fetchone()

            if cliente:
                depois = dict(cliente)
                registrar_auditoria_nosql(
                    entidade_sql="cliente",
                    operacao="UPDATE",
                    id_registro=cpf,
                    ator=_montar_ator_cliente(cpf=cpf, nome=depois["nome"], email=depois["email"]),
                    antes=antes,
                    depois=depois,
                    rota_api=_rota_atual(),
                    resumo=f"Cliente {depois['nome']} atualizou dados cadastrais em Minha Conta"
                )
        else:
            with get_db_cursor() as cursor:
                cursor.execute("""
                    SELECT cpf_cliente, nome, email, telefone
                    FROM public.cliente
                    WHERE cpf_cliente = %s
                """, (cpf,))
                cliente = cursor.fetchone()

        if not cliente:
            return jsonify({"erro": "Cliente não encontrado."}), 404

        return jsonify({
            "cliente": {
                "cpf": cliente["cpf_cliente"],
                "nome": cliente["nome"],
                "email": cliente["email"],
                "telefone": cliente["telefone"] or ""
            }
        }), 200

    except UniqueViolation:
        return jsonify({"erro": "Este e-mail já está em uso por outra conta."}), 409

    except Exception:
        current_app.logger.exception("Erro ao acessar Minha Conta")
        return jsonify({"erro": "Não foi possível acessar os dados do cliente."}), 500


# ========================================
# CATÁLOGO DE PRODUTOS (SQL + ESTOQUE + CATEGORIA)
# ========================================

@clientes_bp.route("/api/produtos", methods=["GET"])
def listar_produtos():
    if not session.get("cliente_cpf"):
        return jsonify({"erro": "Faça login para ver os produtos."}), 401

    try:
        with get_db_cursor() as cursor:
            cursor.execute("""
                SELECT
                    p.id_produto,
                    p.nome,
                    p.descricao,
                    p.preco,
                    c.nome AS categoria_nome,
                    COALESCE(e.quantidade, 0) AS estoque,
                    (p.imagem_jpeg IS NOT NULL) AS tem_imagem
                FROM public.produto p
                LEFT JOIN public.categoria c
                    ON c.id_categoria = p.id_categoria
                LEFT JOIN public.estoque e
                    ON e.id_produto = p.id_produto
                WHERE p.ativo = TRUE
                ORDER BY p.id_produto
            """)
            registros = cursor.fetchall()

        produtos = []
        for produto in registros:
            produtos.append({
                "id": produto["id_produto"],
                "nome": produto["nome"],
                "descricao": produto["descricao"] or "",
                "preco": str(produto["preco"]),
                "categoria_nome": produto["categoria_nome"] or "Utilitários",
                "categoria_slug": gerar_slug_categoria(produto["categoria_nome"]),
                "tem_imagem": produto["tem_imagem"],
                "estoque": int(produto["estoque"])
            })

        return jsonify({"produtos": produtos}), 200

    except Exception:
        current_app.logger.exception("Erro ao carregar catálogo")
        return jsonify({"erro": "Não foi possível carregar os produtos."}), 500


# ========================================
# DETALHE DO PRODUTO (CONSULTA POLIGLOTA SQL + MONGODB)
# ========================================

# BPT ETAPA 3 — foto de produto, acessível apenas no catálogo autenticado
@clientes_bp.route("/api/produtos/<int:id_produto>/imagem", methods=["GET"])
def imagem_produto_cliente(id_produto):
    if not session.get("cliente_cpf"):
        return jsonify({"erro": "Faça login para ver o produto."}), 401
    with get_db_cursor() as cursor:
        cursor.execute("SELECT imagem_jpeg FROM public.produto WHERE id_produto = %s AND ativo = TRUE", (id_produto,))
        registro = cursor.fetchone()
    if not registro or registro["imagem_jpeg"] is None:
        return jsonify({"erro": "Foto não encontrada."}), 404
    return Response(bytes(registro["imagem_jpeg"]), mimetype="image/jpeg", headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@clientes_bp.route("/api/produtos/<int:id_produto>", methods=["GET"])
def detalhar_produto(id_produto):
    if not session.get("cliente_cpf"):
        return jsonify({"erro": "Faça login para ver o produto."}), 401

    try:
        with get_db_cursor() as cursor:
            cursor.execute("""
                SELECT
                    p.id_produto,
                    p.nome,
                    p.descricao,
                    p.preco,
                    c.nome AS categoria_nome,
                    COALESCE(e.quantidade, 0) AS estoque,
                    (p.imagem_jpeg IS NOT NULL) AS tem_imagem
                FROM public.produto p
                LEFT JOIN public.categoria c
                    ON c.id_categoria = p.id_categoria
                LEFT JOIN public.estoque e
                    ON e.id_produto = p.id_produto
                WHERE p.id_produto = %s
                  AND p.ativo = TRUE
                LIMIT 1
            """, (id_produto,))
            produto = cursor.fetchone()

        if not produto:
            return jsonify({"erro": "Produto não encontrado."}), 404

        especificacoes_nosql = buscar_ficha_tecnica_nosql(id_produto)

        return jsonify({
            "produto": {
                "id": produto["id_produto"],
                "nome": produto["nome"],
                "descricao": produto["descricao"] or "",
                "preco": str(produto["preco"]),
                "categoria_nome": produto["categoria_nome"] or "Utilitários",
                "categoria_slug": gerar_slug_categoria(produto["categoria_nome"]),
                "tem_imagem": produto["tem_imagem"],
                "estoque": int(produto["estoque"]),
                "especificacoes": especificacoes_nosql
            }
        }), 200

    except Exception:
        current_app.logger.exception("Erro ao carregar detalhes do produto")
        return jsonify({"erro": "Não foi possível carregar os detalhes do produto."}), 500


# ========================================
# HISTÓRICO DE PEDIDOS COM PRODUTOS
# ========================================

@clientes_bp.route("/api/meus-pedidos", methods=["GET"])
def meus_pedidos():
    cpf = session.get("cliente_cpf")

    if not cpf:
        return jsonify({"erro": "Cliente não autenticado."}), 401

    try:
        with get_db_cursor() as cursor:
            cursor.execute("""
                SELECT DISTINCT ON (ped.id_pedido)
                    ped.id_pedido,
                    ped.data_pedido,
                    ped.status,
                    ped.total,
                    pag.metodo AS metodo_pagamento,
                    pag.status AS status_pagamento,
                    pag.data_pagamento,
                    (SELECT ce.id_combo FROM public.combo_empresarial ce WHERE ce.id_pedido=ped.id_pedido) AS id_combo
                FROM public.pedido ped
                LEFT JOIN public.pagamento pag
                    ON pag.id_pedido = ped.id_pedido
                WHERE ped.cpf_cliente = %s
                ORDER BY ped.id_pedido DESC, pag.id_pagamento DESC
            """, (cpf,))

            registros = cursor.fetchall()
            registros.sort(
                key=lambda r: (str(r["data_pedido"] or ""), int(r["id_pedido"])),
                reverse=True
            )

            ids = [p["id_pedido"] for p in registros]
            produtos_por_pedido = {pedido_id: [] for pedido_id in ids}

            if ids:
                cursor.execute("""
                    SELECT
                        ip.id_pedido,
                        p.nome,
                        ip.quantidade,
                        ip.preco_unitario
                    FROM public.item_pedido ip
                    JOIN public.produto p
                        ON p.id_produto = ip.id_produto
                    WHERE ip.id_pedido = ANY(%s)
                    ORDER BY ip.id_pedido
                """, (ids,))

                for item in cursor.fetchall():
                    produtos_por_pedido[item["id_pedido"]].append({
                        "nome": item["nome"],
                        "quantidade": item["quantidade"],
                        "preco": str(item["preco_unitario"])
                    })

        pedidos = []
        for pedido in registros:
            pedidos.append({
                "id": pedido["id_pedido"],
                "data": pedido["data_pedido"].isoformat() if pedido["data_pedido"] else None,
                "status": pedido["status"],
                "total": str(pedido["total"]),
                "metodo_pagamento": pedido["metodo_pagamento"] or "",
                "status_pagamento": pedido["status_pagamento"] or "",
                "data_pagamento": (
                    pedido["data_pagamento"].isoformat()
                    if pedido["data_pagamento"] else None
                ),
                "id_combo": str(pedido["id_combo"]) if pedido["id_combo"] is not None else None,
                "produtos": produtos_por_pedido[pedido["id_pedido"]]
            })

        return jsonify({"pedidos": pedidos}), 200

    except Exception:
        current_app.logger.exception("Erro ao buscar histórico de pedidos")
        return jsonify({"erro": "Não foi possível carregar os pedidos."}), 500


# ========================================
# FINALIZAR PEDIDO (ACID + FOR UPDATE + CONFIRMAÇÃO DE PAGAMENTO + MONGODB)
# ========================================

@clientes_bp.route("/api/finalizar-pedido", methods=["POST"])
def finalizar_pedido():
    cpf = session.get("cliente_cpf")

    if not cpf:
        return jsonify({"erro": "Faça login para finalizar a compra."}), 401

    dados = request.get_json(silent=True) or {}
    carrinho = dados.get("produtos")
    metodo_raw = dados.get("metodo_pagamento") or dados.get("pagamento") or "PIX"
    metodo_pagamento = normalizar_metodo_pagamento(metodo_raw)
    confirmar_agora = bool(dados.get("confirmar_agora", False))

    if not metodo_pagamento:
        return jsonify({
            "erro": "Forma de pagamento inválida. Use PIX, Cartão de Crédito ou Débito."
        }), 400

    if not isinstance(carrinho, list) or not 1 <= len(carrinho) <= 30:
        return jsonify({"erro": "Carrinho vazio ou inválido."}), 400

    quantidades = {}
    for item in carrinho:
        if not isinstance(item, dict):
            return jsonify({"erro": "Produto inválido."}), 400

        produto_id = item.get("id")
        quantidade = item.get("quantidade")

        if (
            type(produto_id) is not int
            or produto_id <= 0
            or type(quantidade) is not int
            or quantidade < 1
            or quantidade > 10
        ):
            return jsonify({"erro": "ID ou quantidade inválidos."}), 400

        quantidades[produto_id] = quantidades.get(produto_id, 0) + quantidade

        if quantidades[produto_id] > 10:
            return jsonify({"erro": "Máximo de 10 unidades por produto."}), 400

    ids_ordenados = sorted(quantidades.keys())
    status_pedido_inicial = "PAGO" if confirmar_agora else "PENDENTE"
    status_pagamento_inicial = "APROVADO" if confirmar_agora else "AGUARDANDO"

    movimentacoes_estoque = []
    itens_resumo = []
    entregas_criadas = []
    nome_cliente = ""

    try:
        with get_db_cursor(commit=True) as cursor:
            cursor.execute(
                "SELECT nome, email FROM public.cliente WHERE cpf_cliente = %s LIMIT 1",
                (cpf,)
            )
            cli_row = cursor.fetchone() or {}
            nome_cliente = cli_row.get("nome", "")
            email_cliente = cli_row.get("email", "")

            cursor.execute("""
                SELECT id_produto, nome, preco
                FROM public.produto
                WHERE id_produto = ANY(%s)
                  AND ativo = TRUE
            """, (ids_ordenados,))

            produtos_banco = {
                p["id_produto"]: {
                    "nome": p["nome"],
                    "preco": Decimal(str(p["preco"]))
                }
                for p in cursor.fetchall()
            }

            if len(produtos_banco) != len(quantidades):
                return jsonify({"erro": "Há produtos indisponíveis no carrinho."}), 400

            cursor.execute("""
                SELECT id_produto, quantidade
                FROM public.estoque
                WHERE id_produto = ANY(%s)
                ORDER BY id_produto
                FOR UPDATE
            """, (ids_ordenados,))

            estoques_travados = {
                row["id_produto"]: int(row["quantidade"])
                for row in cursor.fetchall()
            }

            for pid in ids_ordenados:
                disponivel = estoques_travados.get(pid, 0)
                solicitado = quantidades[pid]
                if disponivel < solicitado:
                    nome_prod = produtos_banco[pid]["nome"]
                    return jsonify({
                        "erro": f"Estoque insuficiente para '{nome_prod}'. Disponível: {disponivel} licença(s)."
                    }), 409

            total = sum(
                (produtos_banco[pid]["preco"] * qtd for pid, qtd in quantidades.items()),
                Decimal("0.00")
            ).quantize(Decimal("0.01"))

            if total <= 0 or total > Decimal("999999.99"):
                return jsonify({"erro": "Total do pedido inválido."}), 400

            for pid in ids_ordenados:
                qtd = quantidades[pid]
                saldo_antes = estoques_travados[pid]
                saldo_depois = saldo_antes - qtd
                cursor.execute("""
                    UPDATE public.estoque
                    SET quantidade = quantidade - %s
                    WHERE id_produto = %s
                """, (qtd, pid))
                movimentacoes_estoque.append({
                    "id_produto": pid,
                    "nome_produto": produtos_banco[pid]["nome"],
                    "saldo_antes": saldo_antes,
                    "saldo_depois": saldo_depois,
                    "delta": -qtd
                })

            cursor.execute("""
                INSERT INTO public.pedido
                    (cpf_cliente, data_pedido, status, total)
                VALUES (%s, CURRENT_DATE, %s, %s)
                RETURNING id_pedido
            """, (cpf, status_pedido_inicial, total))

            id_pedido = cursor.fetchone()["id_pedido"]

            cursor.execute("""
                INSERT INTO public.pagamento
                    (id_pedido, metodo, status, valor, data_pagamento)
                VALUES (%s, %s, %s, %s, CURRENT_DATE)
                RETURNING id_pagamento
            """, (id_pedido, metodo_pagamento, status_pagamento_inicial, total))
            id_pagamento = cursor.fetchone()["id_pagamento"]

            for pid in ids_ordenados:
                qtd = quantidades[pid]
                preco_unit = produtos_banco[pid]["preco"]
                cursor.execute("""
                    INSERT INTO public.item_pedido
                        (id_pedido, id_produto, quantidade, preco_unitario)
                    VALUES (%s, %s, %s, %s)
                """, (id_pedido, pid, qtd, preco_unit))

                itens_resumo.append({
                    "id_produto": pid,
                    "nome": produtos_banco[pid]["nome"],
                    "quantidade": qtd,
                    "preco_unitario": float(preco_unit)
                })

                chave_esd = gerar_chave_esd(id_pedido, pid)
                link_dl = f"https://downloads.backpacktech.com.br/software/{pid}"

                cursor.execute("""
                    INSERT INTO public.entrega
                        (id_pedido, id_produto, chave_ativacao, link_download, status)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id_entrega
                """, (id_pedido, pid, chave_esd, link_dl, "AGUARDANDO_LIBERACAO"))
                id_entrega = cursor.fetchone()["id_entrega"]
                entregas_criadas.append({
                    "id_entrega": id_entrega,
                    "id_produto": pid,
                    "chave_ativacao": chave_esd,
                    "status": "AGUARDANDO_LIBERACAO"
                })

        # Sincroniza telemetria de licenças no MongoDB Atlas
        logs_criados = 0
        extras_nosql = {
            "status_pedido_sql": status_pedido_inicial,
            "metodo_pagamento_sql": metodo_pagamento,
            "status_pagamento_sql": status_pagamento_inicial
        }
        if confirmar_agora:
            extras_nosql["pagamento_confirmado_em"] = datetime.now(timezone.utc).isoformat()

        try:
            logs_criados = sincronizar_venda_com_mongodb(id_pedido, extras_nosql=extras_nosql)
        except Exception as erro_nosql:
            current_app.logger.warning(
                "Pedido #%s salvo no Supabase, mas houve aviso na ponte MongoDB: %s",
                id_pedido,
                erro_nosql
            )

        # Auditoria analítica detalhada no MongoDB Atlas (pedido + baixas de estoque)
        ator = _montar_ator_cliente(cpf=cpf, nome=nome_cliente, email=email_cliente)
        registrar_auditoria_nosql(
            entidade_sql="pedido",
            operacao="INSERT",
            id_registro=id_pedido,
            ator=ator,
            depois={
                "id_pedido": id_pedido,
                "cpf_cliente": cpf,
                "status": status_pedido_inicial,
                "total": float(total),
                "pagamento": {
                    "id_pagamento": id_pagamento,
                    "metodo": metodo_pagamento,
                    "status": status_pagamento_inicial
                },
                "itens": itens_resumo,
                "entregas": entregas_criadas
            },
            rota_api=_rota_atual(),
            resumo=f"Novo pedido #{id_pedido} ({status_pedido_inicial}) no valor de R$ {total} via {metodo_pagamento}",
            metadados={
                "confirmar_agora": confirmar_agora,
                "quantidade_itens": sum(quantidades.values()),
                "movimentacoes_estoque": movimentacoes_estoque
            }
        )

        for mov in movimentacoes_estoque:
            registrar_auditoria_nosql(
                entidade_sql="estoque",
                operacao="UPDATE",
                id_registro=mov["id_produto"],
                ator=ator,
                antes={"id_produto": mov["id_produto"], "quantidade": mov["saldo_antes"]},
                depois={"id_produto": mov["id_produto"], "quantidade": mov["saldo_depois"]},
                rota_api=_rota_atual(),
                resumo=f"Baixa automática de estoque em '{mov['nome_produto']}' ({mov['delta']} un.) pelo pedido #{id_pedido}",
                metadados={"id_pedido": id_pedido, "motivo": "VENDA_LOJA", "delta": mov["delta"]}
            )

        msg = (
            "Pagamento confirmado e pedido registrado com sucesso!"
            if confirmar_agora
            else "Pedido registrado como pendente! Você pode confirmar o pagamento em Meus Pedidos."
        )

        return jsonify({
            "mensagem": msg,
            "id_pedido": id_pedido,
            "status": status_pedido_inicial,
            "status_pagamento": status_pagamento_inicial,
            "metodo_pagamento": metodo_pagamento,
            "total": str(total),
            "logs_mongodb_criados": logs_criados
        }), 201

    except Exception:
        current_app.logger.exception("Erro ao finalizar pedido transacional")
        return jsonify({"erro": "Não foi possível registrar o pedido."}), 500


# ========================================
# CONFIRMAR PAGAMENTO NO HISTÓRICO DE COMPRAS
# ========================================

@clientes_bp.route("/api/meus-pedidos/<int:id_pedido>/confirmar-pagamento", methods=["POST"])
def confirmar_pagamento_pedido(id_pedido):
    cpf = session.get("cliente_cpf")

    if not cpf:
        return jsonify({"erro": "Cliente não autenticado."}), 401

    dados = request.get_json(silent=True) or {}
    metodo_informado = dados.get("metodo_pagamento") or dados.get("pagamento")
    metodo_normalizado = normalizar_metodo_pagamento(metodo_informado) if metodo_informado else ""

    if metodo_informado and not metodo_normalizado:
        return jsonify({
            "erro": "Forma de pagamento inválida. Use PIX, Cartão de Crédito ou Cartão de Débito."
        }), 400

    try:
        with get_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT id_pedido, status, total
                FROM public.pedido
                WHERE id_pedido = %s
                  AND cpf_cliente = %s
                FOR UPDATE
            """, (id_pedido, cpf))
            pedido = cursor.fetchone()

            if not pedido:
                return jsonify({"erro": "Pedido não encontrado para esta conta."}), 404

            # ETAPA 4.7 — somente o fluxo empresarial pode alterar o pagamento.
            cursor.execute('SELECT id_combo FROM public.combo_empresarial WHERE id_pedido=%s', (id_pedido,))
            if cursor.fetchone():
                return jsonify({'erro':'Gerencie este pedido na página Combos Empresariais.'}),409

            status_atual = (pedido["status"] or "").upper()
            if status_atual in ("PAGO", "CONCLUIDO"):
                return jsonify({"erro": "Este pedido já possui pagamento confirmado."}), 409
            if status_atual == "CANCELADO":
                return jsonify({"erro": "Não é possível confirmar o pagamento de um pedido cancelado."}), 409

            cursor.execute("""
                SELECT id_pagamento, metodo, status
                FROM public.pagamento
                WHERE id_pedido = %s
                ORDER BY id_pagamento DESC
                LIMIT 1
                FOR UPDATE
            """, (id_pedido,))
            pagamento_existente = cursor.fetchone()

            metodo_anterior = pagamento_existente["metodo"] if pagamento_existente else None
            status_pag_anterior = pagamento_existente["status"] if pagamento_existente else None

            metodo_final = (
                metodo_normalizado
                or metodo_anterior
                or "PIX"
            )

            if pagamento_existente:
                cursor.execute("""
                    UPDATE public.pagamento
                    SET metodo = %s,
                        status = 'APROVADO',
                        data_pagamento = CURRENT_DATE
                    WHERE id_pagamento = %s
                """, (metodo_final, pagamento_existente["id_pagamento"]))
            else:
                valor_pedido = Decimal(str(pedido["total"] or "0"))
                if valor_pedido <= 0:
                    return jsonify({"erro": "Valor do pedido inválido para confirmação de pagamento."}), 400
                cursor.execute("""
                    INSERT INTO public.pagamento
                        (id_pedido, metodo, status, valor, data_pagamento)
                    VALUES (%s, %s, 'APROVADO', %s, CURRENT_DATE)
                """, (id_pedido, metodo_final, valor_pedido))

            cursor.execute("""
                UPDATE public.pedido
                SET status = 'PAGO'
                WHERE id_pedido = %s
            """, (id_pedido,))

            cursor.execute("""
                SELECT ip.id_produto
                FROM public.item_pedido ip
                LEFT JOIN public.entrega e
                    ON e.id_pedido = ip.id_pedido
                   AND e.id_produto = ip.id_produto
                WHERE ip.id_pedido = %s
                  AND e.id_entrega IS NULL
            """, (id_pedido,))
            itens_sem_entrega = cursor.fetchall()

            for item in itens_sem_entrega:
                pid = item["id_produto"]
                chave_esd = gerar_chave_esd(id_pedido, pid)
                link_dl = f"https://downloads.backpacktech.com.br/software/{pid}"
                cursor.execute("""
                    INSERT INTO public.entrega
                        (id_pedido, id_produto, chave_ativacao, link_download, status)
                    VALUES (%s, %s, %s, %s, 'AGUARDANDO_LIBERACAO')
                """, (id_pedido, pid, chave_esd, link_dl))

        try:
            sincronizar_venda_com_mongodb(
                id_pedido,
                extras_nosql={
                    "status_pedido_sql": "PAGO",
                    "metodo_pagamento_sql": metodo_final,
                    "status_pagamento_sql": "APROVADO",
                    "pagamento_confirmado_em": datetime.now(timezone.utc).isoformat()
                }
            )
        except Exception as erro_nosql:
            current_app.logger.warning(
                "Pagamento do pedido #%s confirmado no Supabase, aviso no MongoDB: %s",
                id_pedido,
                erro_nosql
            )

        registrar_auditoria_nosql(
            entidade_sql="pagamento",
            operacao="UPDATE",
            id_registro=id_pedido,
            ator=_montar_ator_cliente(cpf=cpf),
            antes={
                "status_pedido": status_atual,
                "metodo_pagamento": metodo_anterior,
                "status_pagamento": status_pag_anterior
            },
            depois={
                "status_pedido": "PAGO",
                "metodo_pagamento": metodo_final,
                "status_pagamento": "APROVADO"
            },
            rota_api=_rota_atual(),
            resumo=f"Cliente confirmou pagamento do pedido #{id_pedido} via {metodo_final}",
            metadados={"total": float(pedido["total"] or 0), "entregas_provisionadas": len(itens_sem_entrega)}
        )

        return jsonify({
            "mensagem": f"Pagamento do pedido #{id_pedido} confirmado com sucesso!",
            "id_pedido": id_pedido,
            "status": "PAGO",
            "metodo_pagamento": metodo_final,
            "status_pagamento": "APROVADO"
        }), 200

    except Exception:
        current_app.logger.exception("Erro ao confirmar pagamento do pedido")
        return jsonify({"erro": "Não foi possível confirmar o pagamento."}), 500


# ========================================
# CANCELAR PEDIDO PENDENTE (ESTORNA ESTOQUE + REVOGA ENTREGA + MONGODB)
# ========================================

@clientes_bp.route("/api/meus-pedidos/<int:id_pedido>/cancelar", methods=["POST"])
def cancelar_pedido_cliente(id_pedido):
    cpf = session.get("cliente_cpf")

    if not cpf:
        return jsonify({"erro": "Cliente não autenticado."}), 401

    estornos_estoque = []

    try:
        with get_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT id_pedido, status, total
                FROM public.pedido
                WHERE id_pedido = %s
                  AND cpf_cliente = %s
                FOR UPDATE
            """, (id_pedido, cpf))
            pedido = cursor.fetchone()

            if not pedido:
                return jsonify({"erro": "Pedido não encontrado."}), 404

            # ETAPA 4.7 — somente o fluxo empresarial pode alterar o pagamento.
            cursor.execute('SELECT id_combo FROM public.combo_empresarial WHERE id_pedido=%s', (id_pedido,))
            if cursor.fetchone():
                return jsonify({'erro':'Gerencie este pedido na página Combos Empresariais.'}),409

            if (pedido["status"] or "").upper() != "PENDENTE":
                return jsonify({
                    "erro": "Apenas pedidos com status PENDENTE podem ser cancelados pelo cliente."
                }), 409

            cursor.execute("""
                SELECT EXISTS (
                    SELECT 1 FROM public.entrega WHERE id_pedido = %s
                ) AS teve_baixa_estoque
            """, (id_pedido,))
            teve_baixa = cursor.fetchone()["teve_baixa_estoque"]

            if teve_baixa:
                cursor.execute("""
                    SELECT id_produto, quantidade
                    FROM public.item_pedido
                    WHERE id_pedido = %s
                    ORDER BY id_produto
                """, (id_pedido,))
                itens = cursor.fetchall()
                for item in itens:
                    cursor.execute("""
                        UPDATE public.estoque
                        SET quantidade = quantidade + %s
                        WHERE id_produto = %s
                        RETURNING quantidade
                    """, (item["quantidade"], item["id_produto"]))
                    novo_saldo = cursor.fetchone()
                    estornos_estoque.append({
                        "id_produto": item["id_produto"],
                        "delta": int(item["quantidade"]),
                        "saldo_depois": int(novo_saldo["quantidade"]) if novo_saldo else None
                    })

            cursor.execute("""
                UPDATE public.pedido
                SET status = 'CANCELADO'
                WHERE id_pedido = %s
            """, (id_pedido,))

            cursor.execute("""
                UPDATE public.pagamento
                SET status = 'RECUSADO'
                WHERE id_pedido = %s
                  AND status = 'AGUARDANDO'
            """, (id_pedido,))

            cursor.execute("""
                UPDATE public.entrega
                SET status = 'REVOGADA'
                WHERE id_pedido = %s
            """, (id_pedido,))

        try:
            sincronizar_venda_com_mongodb(
                id_pedido,
                extras_nosql={
                    "status_pedido_sql": "CANCELADO",
                    "status_pagamento_sql": "RECUSADO",
                    "status_licenca_sql": "REVOGADA"
                }
            )
        except Exception as erro_nosql:
            current_app.logger.warning(
                "Pedido #%s cancelado no Supabase, aviso no MongoDB: %s",
                id_pedido,
                erro_nosql
            )

        ator = _montar_ator_cliente(cpf=cpf)
        registrar_auditoria_nosql(
            entidade_sql="pedido",
            operacao="UPDATE",
            id_registro=id_pedido,
            ator=ator,
            antes={"status": "PENDENTE"},
            depois={"status": "CANCELADO"},
            rota_api=_rota_atual(),
            resumo=f"Cliente cancelou o pedido pendente #{id_pedido}",
            metadados={
                "total": float(pedido["total"] or 0),
                "estornos_estoque": estornos_estoque,
                "entregas_revogadas": teve_baixa
            }
        )

        for est in estornos_estoque:
            saldo_depois = est["saldo_depois"]
            saldo_antes = (saldo_depois - est["delta"]) if saldo_depois is not None else None
            registrar_auditoria_nosql(
                entidade_sql="estoque",
                operacao="UPDATE",
                id_registro=est["id_produto"],
                ator=ator,
                antes={"id_produto": est["id_produto"], "quantidade": saldo_antes},
                depois={"id_produto": est["id_produto"], "quantidade": saldo_depois},
                rota_api=_rota_atual(),
                resumo=f"Estorno de estoque (+{est['delta']} un.) pelo cancelamento do pedido #{id_pedido}",
                metadados={"id_pedido": id_pedido, "motivo": "CANCELAMENTO_CLIENTE", "delta": est["delta"]}
            )

        return jsonify({
            "mensagem": f"Pedido #{id_pedido} cancelado com sucesso!",
            "id_pedido": id_pedido,
            "status": "CANCELADO"
        }), 200

    except Exception:
        current_app.logger.exception("Erro ao cancelar pedido")
        return jsonify({"erro": "Não foi possível cancelar o pedido."}), 500


# ========================================
# MINHAS LICENÇAS (SQL + TELEMETRIA MONGODB)
# ========================================

@clientes_bp.route("/api/minhas-licencas", methods=["GET"])
def minhas_licencas():
    cpf = session.get("cliente_cpf")

    if not cpf:
        return jsonify({"erro": "Cliente não autenticado."}), 401

    try:
        with get_db_cursor() as cursor:
            cursor.execute("""
                SELECT
                    e.id_entrega,
                    e.unidade_combo,
                    (SELECT ce.id_combo FROM public.combo_empresarial ce WHERE ce.id_pedido=ip.id_pedido) AS id_combo,
                    ip.quantidade AS quantidade_comprada,
                    ip.id_pedido,
                    ip.id_produto,
                    pr.nome,
                    ped.status AS status_pedido,
                    e.status AS status_entrega,
                    e.chave_ativacao,
                    e.link_download,
                    e.data_liberacao,
                    e.data_expiracao
                FROM public.item_pedido ip
                JOIN public.pedido ped
                    ON ped.id_pedido = ip.id_pedido
                JOIN public.produto pr
                    ON pr.id_produto = ip.id_produto
                LEFT JOIN public.entrega e
                    ON e.id_pedido = ip.id_pedido
                    AND e.id_produto = ip.id_produto
                WHERE ped.cpf_cliente = %s
                  AND (e.unidade_combo IS NULL OR EXISTS (SELECT 1 FROM public.combo_empresarial ce WHERE ce.id_pedido=ped.id_pedido AND ce.status='CONCLUIDO'))
                ORDER BY ip.id_pedido DESC, ip.id_produto ASC, e.unidade_combo ASC
            """, (cpf,))
            registros = cursor.fetchall()

        ids_entrega = [r["id_entrega"] for r in registros if r["id_entrega"] is not None]
        telemetria_por_entrega = buscar_telemetria_licencas_nosql(ids_entrega)

        licencas = []
        for item in registros:
            status_pedido = (item["status_pedido"] or "").upper()
            status_entrega = (item["status_entrega"] or "").upper()

            pedido_pago = status_pedido in ("PAGO", "CONCLUIDO")
            entrega_liberada = status_entrega in ("ENVIADA_EMAIL", "ATIVADA")
            revogada = status_entrega == "REVOGADA" or status_pedido == "CANCELADO"

            disponivel = pedido_pago and entrega_liberada and not revogada

            if revogada:
                situacao = "Licença revogada / cancelada"
            elif disponivel:
                situacao = "Licença disponível"
            elif not pedido_pago:
                situacao = "Aguardando pagamento"
            else:
                situacao = "Pagamento confirmado — aguardando liberação"

            tel = telemetria_por_entrega.get(item["id_entrega"], {})

            licencas.append({
                "id_entrega": item["id_entrega"],
                "pedido": item["id_pedido"],
                "unidade_combo": item["unidade_combo"],
                "id_combo": str(item["id_combo"]) if item["id_combo"] is not None else None,
                "id_produto": item["id_produto"],
                "quantidade_comprada": item["quantidade_comprada"],
                "produto": item["nome"],
                "status": situacao,
                "chave": item["chave_ativacao"] if disponivel else None,
                "download": item["link_download"] if disponivel else None,
                "data_liberacao": (
                    item["data_liberacao"].isoformat()
                    if disponivel and item["data_liberacao"]
                    else None
                ),
                "data_expiracao": (
                    item["data_expiracao"].isoformat()
                    if disponivel and item["data_expiracao"]
                    else None
                ),
                "tentativas_ativacao": int(tel.get("tentativas_ativacao", 0))
            })

        return jsonify({"licencas": licencas}), 200

    except Exception:
        current_app.logger.exception("Erro ao carregar licenças")
        return jsonify({"erro": "Não foi possível carregar as licenças."}), 500


# ========================================
# TELEMETRIA AUTOMÁTICA NO MONGODB AO ACESSAR/ATIVAR CHAVE
# ========================================

@clientes_bp.route("/api/minhas-licencas/<int:id_entrega>/registrar-acesso", methods=["POST"])
def registrar_acesso_licenca(id_entrega):
    cpf = session.get("cliente_cpf")

    if not cpf:
        return jsonify({"erro": "Cliente não autenticado."}), 401

    dados = request.get_json(silent=True) or {}
    acao = str(dados.get("acao") or "COPIA_ATIVACAO_CHAVE").strip().upper()[:40]

    try:
        with get_db_cursor() as cursor:
            cursor.execute("""
                SELECT
                    e.id_entrega,
                    e.id_pedido,
                    e.id_produto,
                    e.chave_ativacao,
                    e.status AS status_entrega,
                    ped.status AS status_pedido,
                    pr.nome AS nome_software
                FROM public.entrega e
                JOIN public.pedido ped
                    ON ped.id_pedido = e.id_pedido
                JOIN public.produto pr
                    ON pr.id_produto = e.id_produto
                WHERE e.id_entrega = %s
                  AND ped.cpf_cliente = %s
                LIMIT 1
            """, (id_entrega, cpf))
            registro = cursor.fetchone()

        if not registro:
            return jsonify({"erro": "Licença não encontrada para este cliente."}), 404

        if (
            (registro["status_pedido"] or "").upper() not in ("PAGO", "CONCLUIDO")
            or (registro["status_entrega"] or "").upper() not in ("ENVIADA_EMAIL", "ATIVADA")
        ):
            return jsonify({"erro": "Esta licença ainda não está liberada para ativação."}), 403

        telemetria = registrar_telemetria_licenca_nosql(
            id_entrega_sql=id_entrega,
            ip_cliente=request.headers.get("X-Forwarded-For", request.remote_addr),
            user_agent=request.headers.get("User-Agent", ""),
            acao=acao,
            dados_fallback={
                "id_pedido_sql": registro["id_pedido"],
                "id_produto_sql": registro["id_produto"],
                "software": registro["nome_software"],
                "chave_ativacao": registro["chave_ativacao"],
                "status_licenca_sql": registro["status_entrega"]
            }
        )

        registrar_auditoria_nosql(
            entidade_sql="entrega",
            operacao=acao,
            id_registro=id_entrega,
            ator=_montar_ator_cliente(cpf=cpf),
            rota_api=_rota_atual(),
            resumo=f"Cliente realizou '{acao}' na licença #{id_entrega} ({registro['nome_software']})",
            metadados={
                "id_pedido": registro["id_pedido"],
                "id_produto": registro["id_produto"],
                "software": registro["nome_software"],
                "tentativas_ativacao": int(telemetria.get("tentativas_ativacao", 0))
            }
        )

        return jsonify({
            "mensagem": "Acesso registrado na telemetria de licenças!",
            "tentativas_ativacao": int(telemetria.get("tentativas_ativacao", 0))
        }), 200

    except Exception:
        current_app.logger.exception("Erro ao registrar telemetria de licença")
        return jsonify({"erro": "Não foi possível registrar o acesso da licença."}), 500


# ========================================
# SAIR DA CONTA — BACKPACK TECH
# ========================================

@clientes_bp.route("/api/logout", methods=["POST"])
def logout_cliente():
    cpf = session.get("cliente_cpf")
    if cpf:
        registrar_auditoria_nosql(
            entidade_sql="cliente",
            operacao="LOGOUT",
            id_registro=cpf,
            ator=_montar_ator_cliente(cpf=cpf),
            rota_api=_rota_atual(),
            resumo=f"Cliente encerrou a sessão na loja"
        )
    session.clear()
    return jsonify({"mensagem": "Sessão encerrada com sucesso!"}), 200

# ETAPA 4.3 — Validação empresarial, sem persistência de pedidos.
def validar_dados_empresa_combo(dados):
    import re

    if not isinstance(dados, dict):
        raise ValueError("Informe os dados da empresa.")

    def texto(campo, rotulo, limite):
        valor = dados.get(campo)
        if not isinstance(valor, str) or not valor.strip() or len(valor.strip()) > limite:
            raise ValueError(f"Informe {rotulo} válido (até {limite} caracteres).")
        valor = valor.strip()
        if any(ord(c) < 32 or ord(c) == 127 for c in valor):
            raise ValueError(f"Caracteres inválidos em {rotulo}.")
        return valor

    cnpj = texto("cnpj", "o CNPJ", 18)
    if not re.fullmatch(r"(?:[A-Za-z0-9]{12}[0-9]{2}|[A-Za-z0-9]{2}\.[A-Za-z0-9]{3}\.[A-Za-z0-9]{3}/[A-Za-z0-9]{4}-[0-9]{2})", cnpj):
        raise ValueError("CNPJ inválido. Confira os 14 caracteres.")
    cnpj = re.sub(r"[./-]", "", cnpj).upper()
    if len(set(cnpj)) == 1:
        raise ValueError("CNPJ inválido.")

    def digito(base, pesos):
        resto = sum((ord(c) - 48) * p for c, p in zip(base, pesos)) % 11
        return str(0 if resto < 2 else 11 - resto)

    primeiro = digito(cnpj[:12], (5,4,3,2,9,8,7,6,5,4,3,2))
    segundo = digito(cnpj[:12] + primeiro, (6,5,4,3,2,9,8,7,6,5,4,3,2))
    if cnpj[-2:] != primeiro + segundo:
        raise ValueError("CNPJ inválido. Confira os dígitos verificadores.")

    razao = texto("razao_social", "a razão social", 200)
    responsavel = texto("responsavel", "o responsável", 150)
    email = texto("email_corporativo", "o e-mail corporativo", 254)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Informe um e-mail corporativo válido.")
    telefone = texto("telefone", "o telefone", 30)
    if not re.fullmatch(r"\+?[0-9(). -]+", telefone):
        raise ValueError("Informe um telefone válido.")
    telefone = re.sub(r"[^0-9]", "", telefone)
    if not 10 <= len(telefone) <= 13:
        raise ValueError("Informe um telefone com 10 a 13 dígitos, incluindo o DDD.")
    return {"cnpj": cnpj, "razao_social": razao, "responsavel": responsavel,
            "email_corporativo": email, "telefone": telefone}


@clientes_bp.route("/api/combos/validar-empresa", methods=["POST"])
def validar_empresa_combo():
    if not session.get("cliente_cpf"):
        return jsonify({"erro": "Faça login para continuar."}), 401
    try:
        validar_dados_empresa_combo(request.get_json(silent=True))
    except ValueError as erro:
        return jsonify({"erro": str(erro)}), 400
    return jsonify({"valido": True, "mensagem": "Dados da empresa validados. A situação cadastral será conferida pela equipe."}), 200
# ETAPA 4.4 — solicitação empresarial (sem cobrança ou reserva de estoque)
@clientes_bp.route('/api/combos', methods=['GET', 'POST'])
def solicitacoes_combo_cliente():
    cpf = session.get('cliente_cpf')
    if not cpf:
        return jsonify({'erro': 'Faça login para continuar.'}), 401
    if request.method == 'GET':
        try:
            with get_db_cursor() as cursor:
                cursor.execute('''SELECT id_combo, razao_social, status, subtotal, total, criado_em,
                    percentual_desconto, valor_desconto, observacoes, motivo_recusa, analisado_em, id_pedido,
                    (SELECT p.metodo FROM public.pagamento p WHERE p.id_pedido=combo_empresarial.id_pedido ORDER BY p.id_pagamento DESC LIMIT 1) AS metodo_pagamento
                    FROM public.combo_empresarial WHERE cpf_cliente = %s
                    ORDER BY id_combo DESC LIMIT 20''', (cpf,))
                registros = cursor.fetchall()
            return jsonify({'combos': [dict(id_combo=str(r['id_combo']), razao_social=r['razao_social'],
                status=r['status'], subtotal=str(r['subtotal']), total=str(r['total']),
                criado_em=r['criado_em'].isoformat(),
                # ETAPA 4.6 — resultado da análise para o próprio cliente
                percentual_desconto=str(r['percentual_desconto']), valor_desconto=str(r['valor_desconto']),
                observacoes=r['observacoes'], motivo_recusa=r['motivo_recusa'],
                analisado_em=r['analisado_em'].isoformat() if r['analisado_em'] else None,
                id_pedido=str(r['id_pedido']) if r['id_pedido'] is not None else None, metodo_pagamento=r['metodo_pagamento']) for r in registros]}), 200
        except Exception:
            current_app.logger.exception('Falha ao consultar combos do cliente')
            return jsonify({'erro': 'Não foi possível consultar suas solicitações.'}), 500
    try:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            raise ValueError('Informe os dados da solicitação.')
        empresa = validar_dados_empresa_combo(dados.get('empresa'))
        itens = dados.get('itens')
        if not isinstance(itens, list) or not itens:
            raise ValueError('Selecione pelo menos um software.')
        quantidades = {}
        for item in itens:
            if not isinstance(item, dict):
                raise ValueError('Produto inválido.')
            pid, qtd = item.get('id_produto'), item.get('quantidade')
            if type(pid) is not int or not 0 < pid <= 9223372036854775807 or pid in quantidades:
                raise ValueError('Produto inválido ou repetido.')
            if not isinstance(qtd, str) or not re.fullmatch(r'[0-9]{1,19}', qtd):
                raise ValueError('Informe quantidades inteiras positivas.')
            qtd = int(qtd)
            if not 0 < qtd <= 9223372036854775807:
                raise ValueError('Quantidade fora da capacidade técnica do sistema.')
            quantidades[pid] = qtd
        limite = Decimal('9999999999999999.99')  # numeric(18,2)
        with get_db_cursor(commit=True) as cursor:
            cursor.execute('''SELECT id_produto, nome, preco FROM public.produto
                WHERE ativo = TRUE AND id_produto = ANY(%s) ORDER BY id_produto''', (sorted(quantidades),))
            produtos = cursor.fetchall()
            if len(produtos) != len(quantidades):
                raise ValueError('Um ou mais produtos não estão mais disponíveis no catálogo. Atualize a página.')
            subtotal = Decimal('0.00')
            resumo = []
            for p in produtos:
                pid = p['id_produto']
                preco = Decimal(str(p['preco']))
                valor = preco * quantidades[pid]
                if not preco.is_finite() or preco <= 0 or preco != preco.quantize(Decimal('0.01')) or valor > limite:
                    raise ValueError('Preço ou valor do item fora da capacidade financeira do sistema.')
                subtotal += valor
                resumo.append({'id_produto': pid, 'nome_produto': p['nome'], 'quantidade': quantidades[pid],
                               'preco_unitario': str(preco), 'subtotal': str(valor)})
            if not 0 < subtotal <= limite:
                raise ValueError('Valor total fora da capacidade financeira do sistema.')
            cursor.execute('''INSERT INTO public.combo_empresarial
                (cpf_cliente, cnpj, razao_social, responsavel, email_corporativo, telefone, subtotal)
                VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id_combo, status, subtotal, total''',
                (cpf, empresa['cnpj'], empresa['razao_social'], empresa['responsavel'],
                 empresa['email_corporativo'], empresa['telefone'], subtotal))
            registro = cursor.fetchone()
            id_combo = registro['id_combo']
            for item in resumo:
                cursor.execute('''INSERT INTO public.combo_item
                    (id_combo, id_produto, nome_produto, quantidade, preco_unitario)
                    VALUES (%s,%s,%s,%s,%s)''', (id_combo, item['id_produto'], item['nome_produto'],
                    item['quantidade'], Decimal(item['preco_unitario'])))
        # O PostgreSQL já confirmou a solicitação. Falha no Mongo não deve induzir reenvio.
        try:
            registrar_auditoria_nosql(entidade_sql='combo_empresarial', operacao='INSERT',
                id_registro=id_combo, ator=_montar_ator_cliente(cpf=cpf), rota_api=_rota_atual(),
                resumo=f'Nova solicitação empresarial #{id_combo}',
                depois={'status': registro['status'], 'subtotal': str(subtotal), 'itens': resumo},
                metadados={'quantidade_licencas': sum(quantidades.values()), 'sem_cobranca': True})
        except Exception:
            current_app.logger.exception('Combo salvo, mas a auditoria NoSQL falhou')
        return jsonify({'id_combo': str(id_combo), 'status': registro['status'],
                        'subtotal': str(registro['subtotal']), 'total': str(registro['total']),
                        'mensagem': 'Solicitação enviada para análise.'}), 201
    except ValueError as erro:
        return jsonify({'erro': str(erro)}), 400
    except Exception:
        current_app.logger.exception('Falha ao registrar combo empresarial')
        return jsonify({'erro': 'Não foi possível confirmar o envio. Consulte suas solicitações antes de tentar novamente.'}), 500



# ETAPA 4.7 — pagamento empresarial simulado, sem gerar licencas ainda.
class ErroCompraCombo(Exception):
    pass


@clientes_bp.route('/api/combos/<int:id_combo>/pagamento', methods=['POST'])
def pagamento_combo_cliente(id_combo):
    cpf = session.get('cliente_cpf')
    if not cpf:
        return jsonify({'erro': 'Faça login para continuar.'}), 401
    if not 1 <= id_combo <= 9223372036854775807:
        return jsonify({'erro': 'Protocolo inválido.'}), 400
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({'erro': 'Informe os dados do pagamento.'}), 400
    acao = dados.get('acao')
    if acao not in ('REGISTRAR_PENDENTE', 'CONFIRMAR', 'CANCELAR'):
        return jsonify({'erro': 'Ação inválida.'}), 400
    metodo = dados.get('metodo_pagamento')
    if acao != 'CANCELAR' and metodo not in ('PIX', 'CARTAO_CREDITO', 'CARTAO_DEBITO'):
        return jsonify({'erro': 'Selecione uma forma de pagamento válida.'}), 400
    movimentacoes = []
    try:
        with get_db_cursor(commit=True) as cursor:
            # Exclusao mutua por combo: cliques duplicados nunca criam dois pedidos.
            cursor.execute('''SELECT id_combo, status, id_pedido, subtotal, percentual_desconto, valor_desconto, total
                FROM public.combo_empresarial WHERE id_combo=%s AND cpf_cliente=%s FOR UPDATE''', (id_combo, cpf))
            combo = cursor.fetchone()
            if not combo:
                return jsonify({'erro': 'Solicitação não encontrada para esta conta.'}), 404
            anterior = combo['status']
            total = Decimal(str(combo['total']))
            id_pedido = combo['id_pedido']
            if anterior not in ('APROVADO', 'AGUARDANDO_PAGAMENTO'):
                raise ErroCompraCombo('O combo não está disponível para esta ação. Atualize suas solicitações.')
            if total <= 0 or not total.is_finite():
                raise ErroCompraCombo('Valor aprovado inválido.')
            if anterior == 'APROVADO' and acao == 'CANCELAR':
                # Ainda nao existe pedido ou reserva de estoque.
                novo = 'CANCELADO'
                status_pedido = None
                status_pagamento = None
                cursor.execute('UPDATE public.combo_empresarial SET status=%s WHERE id_combo=%s', (novo,id_combo))
            elif anterior == 'APROVADO':
                if id_pedido is not None:
                    raise ErroCompraCombo('Solicitação já vinculada a um pedido.')
                cursor.execute('''SELECT id_produto, nome_produto, quantidade, preco_unitario, subtotal
                    FROM public.combo_item WHERE id_combo=%s ORDER BY id_produto''', (id_combo,))
                itens = cursor.fetchall()
                if not itens or sum((Decimal(str(i['subtotal'])) for i in itens), Decimal('0')) != combo['subtotal']:
                    raise ErroCompraCombo('Itens ou subtotal inconsistentes. Solicite uma revisão.')
                ids = [i['id_produto'] for i in itens]
                cursor.execute('''SELECT id_produto, quantidade FROM public.estoque
                    WHERE id_produto=ANY(%s) ORDER BY id_produto FOR UPDATE''', (ids,))
                estoques = {r['id_produto']:int(r['quantidade']) for r in cursor.fetchall()}
                cursor.execute('SELECT id_produto FROM public.produto WHERE id_produto=ANY(%s) AND ativo=TRUE', (ids,))
                ativos = {r['id_produto'] for r in cursor.fetchall()}
                faltas = [f"{i['nome_produto']}: {estoques.get(i['id_produto'],0)} disponíveis de {i['quantidade']} solicitadas" +
                          (' (produto inativo)' if i['id_produto'] not in ativos else '')
                          for i in itens if i['id_produto'] not in ativos or estoques.get(i['id_produto'],0)<i['quantidade']]
                if faltas:
                    raise ErroCompraCombo('Estoque ou disponibilidade alterados desde a aprovação. ' + '; '.join(faltas))
                pago = acao == 'CONFIRMAR'
                novo = 'PAGO' if pago else 'AGUARDANDO_PAGAMENTO'
                status_pedido = 'PAGO' if pago else 'PENDENTE'
                status_pagamento = 'APROVADO' if pago else 'AGUARDANDO'
                cursor.execute('''INSERT INTO public.pedido (cpf_cliente,data_pedido,status,total)
                    VALUES (%s,CURRENT_DATE,%s,%s) RETURNING id_pedido''', (cpf,status_pedido,total))
                id_pedido = cursor.fetchone()['id_pedido']
                # O vinculo deve existir antes dos itens para a trigger validar as quantidades.
                cursor.execute('UPDATE public.combo_empresarial SET status=%s,id_pedido=%s WHERE id_combo=%s', (novo,id_pedido,id_combo))
                cursor.execute('''INSERT INTO public.pagamento (id_pedido,metodo,status,valor,data_pagamento)
                    VALUES (%s,%s,%s,%s,CURRENT_DATE)''', (id_pedido,metodo,status_pagamento,total))
                for i in itens:
                    pid,qtd = i['id_produto'],int(i['quantidade'])
                    cursor.execute('''INSERT INTO public.item_pedido (id_pedido,id_produto,quantidade,preco_unitario)
                        VALUES (%s,%s,%s,%s)''', (id_pedido,pid,qtd,i['preco_unitario']))
                    cursor.execute('UPDATE public.estoque SET quantidade=quantidade-%s WHERE id_produto=%s', (qtd,pid))
                    movimentacoes.append({'id_produto':pid,'antes':estoques[pid],'depois':estoques[pid]-qtd})
            else:
                # Pedido pendente ja reservou estoque. Confirma sem nova baixa ou cancela devolvendo saldo.
                if acao == 'REGISTRAR_PENDENTE':
                    raise ErroCompraCombo('Já existe um pedido aguardando pagamento.')
                cursor.execute('SELECT id_pedido,status,total FROM public.pedido WHERE id_pedido=%s AND cpf_cliente=%s FOR UPDATE', (id_pedido,cpf))
                pedido = cursor.fetchone()
                if not pedido or pedido['status']!='PENDENTE' or pedido['total']!=total:
                    raise ErroCompraCombo('O pedido vinculado está inconsistente. Procure a equipe.')
                cursor.execute('SELECT id_pagamento,status,valor,metodo FROM public.pagamento WHERE id_pedido=%s FOR UPDATE', (id_pedido,))
                pagamentos = cursor.fetchall()
                if len(pagamentos)!=1 or pagamentos[0]['status']!='AGUARDANDO' or pagamentos[0]['valor']!=total:
                    raise ErroCompraCombo('O pagamento vinculado está inconsistente. Procure a equipe.')
                pagamento = pagamentos[0]
                if acao == 'CANCELAR':
                    cursor.execute('SELECT id_produto,quantidade FROM public.item_pedido WHERE id_pedido=%s ORDER BY id_produto', (id_pedido,))
                    itens = cursor.fetchall()
                    cursor.execute('SELECT id_produto,quantidade FROM public.combo_item WHERE id_combo=%s ORDER BY id_produto', (id_combo,))
                    esperados = cursor.fetchall()
                    if not itens or [dict(i) for i in itens]!=[dict(i) for i in esperados]:
                        raise ErroCompraCombo('Itens do pedido divergentes. Procure a equipe antes de cancelar.')
                    ids = [i['id_produto'] for i in itens]
                    cursor.execute('SELECT id_produto,quantidade FROM public.estoque WHERE id_produto=ANY(%s) ORDER BY id_produto FOR UPDATE', (ids,))
                    estoques = {r['id_produto']:int(r['quantidade']) for r in cursor.fetchall()}
                    if len(estoques)!=len(ids):
                        raise ErroCompraCombo('Estoque inconsistente. Procure a equipe.')
                    for i in itens:
                        pid,qtd=i['id_produto'],int(i['quantidade'])
                        cursor.execute('UPDATE public.estoque SET quantidade=quantidade+%s WHERE id_produto=%s', (qtd,pid))
                        movimentacoes.append({'id_produto':pid,'antes':estoques[pid],'depois':estoques[pid]+qtd})
                    novo=status_pedido='CANCELADO'
                    status_pagamento='RECUSADO'
                    metodo=pagamento['metodo']
                else:
                    novo=status_pedido='PAGO'
                    status_pagamento='APROVADO'
                cursor.execute('UPDATE public.pagamento SET status=%s,metodo=%s,data_pagamento=CURRENT_DATE WHERE id_pagamento=%s', (status_pagamento,metodo,pagamento['id_pagamento']))
                cursor.execute('UPDATE public.pedido SET status=%s WHERE id_pedido=%s', (status_pedido,id_pedido))
                cursor.execute('UPDATE public.combo_empresarial SET status=%s WHERE id_combo=%s', (novo,id_combo))
        # Somente depois do COMMIT. Nenhum log de licenca ficticio e criado nesta fase.
        auditado=True
        meta={'id_combo':str(id_combo),'id_pedido':str(id_pedido) if id_pedido is not None else None,
              'subtotal':str(combo['subtotal']),'percentual_desconto':str(combo['percentual_desconto']),
              'valor_desconto':str(combo['valor_desconto']),'total':str(total),
              'metodo_pagamento':metodo,'status_pagamento':status_pagamento,'pagamento_simulado':True}
        try:
            ator=_montar_ator_cliente(cpf=cpf)
            auditado=bool(registrar_auditoria_nosql(entidade_sql='combo_empresarial',operacao='STATUS_CHANGE',id_registro=id_combo,
                ator=ator,antes={'status':anterior},depois={'status':novo},rota_api=_rota_atual(),
                resumo=f'Compra empresarial #{id_combo}: {novo}',metadados=meta))
            if id_pedido is not None:
                auditado=bool(registrar_auditoria_nosql(entidade_sql='pedido',operacao='INSERT' if anterior=='APROVADO' else 'STATUS_CHANGE',
                    id_registro=id_pedido,ator=ator,depois={'status':status_pedido,'total':str(total)},rota_api=_rota_atual(),
                    resumo=f'Pedido empresarial #{id_pedido}',metadados=meta)) and auditado
                auditado=bool(registrar_auditoria_nosql(entidade_sql='pagamento',operacao='INSERT' if anterior=='APROVADO' else 'UPDATE',
                    id_registro=id_pedido,ator=ator,depois={'status':status_pagamento,'valor':str(total),'metodo':metodo},
                    rota_api=_rota_atual(),resumo=f'Pagamento simulado do pedido empresarial #{id_pedido}',metadados=meta)) and auditado
            for m in movimentacoes:
                auditado=bool(registrar_auditoria_nosql(entidade_sql='estoque',operacao='UPDATE',id_registro=m['id_produto'],ator=ator,
                    antes={'quantidade':m['antes']},depois={'quantidade':m['depois']},rota_api=_rota_atual(),
                    resumo=f'Movimentação do combo #{id_combo}',metadados=meta)) and auditado
        except Exception:
            auditado=False
            current_app.logger.exception('Compra empresarial salva, mas auditoria NoSQL falhou')
        mensagens={'PAGO':'Pagamento simulado confirmado! Aguardando liberação das licenças pela equipe.',
                   'AGUARDANDO_PAGAMENTO':'Pedido registrado. O estoque foi reservado até a confirmação ou o cancelamento.',
                   'CANCELADO':'Combo cancelado com sucesso.'}
        return jsonify({'mensagem':mensagens[novo],'status':novo,'id_pedido':str(id_pedido) if id_pedido is not None else None,
                        'total':str(total),'auditoria_registrada':auditado}),200
    except ErroCompraCombo as erro:
        return jsonify({'erro':str(erro)}),409
    except Exception as erro:
        current_app.logger.exception('Falha na compra empresarial')
        if getattr(erro,'pgcode',None) in ('22003','23514','23505','22001'):
            return jsonify({'erro':'Os valores ou quantidades ultrapassam uma restrição do banco. Nenhuma compra foi registrada nesta tentativa. Confira o schema com a equipe.'}),409
        return jsonify({'erro':'Não foi possível confirmar a operação. Atualize suas solicitações antes de tentar novamente.'}),500


# ETAPA 4.8 — exportação privada das chaves empresariais já liberadas.
@clientes_bp.route('/api/combos/<int:id_combo>/licencas.csv', methods=['GET'])
def exportar_licencas_combo(id_combo):
    import csv
    from io import StringIO
    cpf=session.get('cliente_cpf')
    if not cpf:
        return jsonify({'erro':'Faça login para continuar.'}),401
    if not 1 <= id_combo <= 9223372036854775807:
        return jsonify({'erro':'Protocolo inválido.'}),400
    try:
        with get_db_cursor() as cursor:
            cursor.execute('''SELECT c.id_pedido,c.status,p.status AS pedido_status,
                (SELECT SUM(quantidade) FROM public.combo_item WHERE id_combo=c.id_combo) AS quantidade
                FROM public.combo_empresarial c LEFT JOIN public.pedido p ON p.id_pedido=c.id_pedido
                WHERE c.id_combo=%s AND c.cpf_cliente=%s''',(id_combo,cpf))
            combo=cursor.fetchone()
            if not combo: return jsonify({'erro':'Combo não encontrado.'}),404
            if combo['status']!='CONCLUIDO' or combo['pedido_status']!='CONCLUIDO':
                return jsonify({'erro':'As licenças ainda não foram liberadas.'}),409
            cursor.execute('''SELECT i.nome_produto,e.unidade_combo,e.chave_ativacao,e.link_download
                FROM public.entrega e JOIN public.combo_item i ON i.id_combo=%s AND i.id_produto=e.id_produto
                WHERE e.id_pedido=%s AND e.unidade_combo IS NOT NULL AND e.status IN ('ENVIADA_EMAIL','ATIVADA')
                ORDER BY e.id_produto,e.unidade_combo''',(id_combo,combo['id_pedido']))
            registros=cursor.fetchall()
        if len(registros)!=combo['quantidade']:
            return jsonify({'erro':'Quantidade de licenças disponíveis divergente. Procure a equipe.'}),409
        def seguro(valor):
            texto=str(valor or '')
            return "'"+texto if texto.lstrip().startswith(('=','+','-','@')) or texto.startswith(('\t','\r','\n')) else texto
        arquivo=StringIO();writer=csv.writer(arquivo,delimiter=';')
        writer.writerow(['Software','Unidade','Chave demonstrativa','Link de download'])
        for r in registros:
            writer.writerow([seguro(r['nome_produto']),r['unidade_combo'],seguro(r['chave_ativacao']),seguro(r['link_download'])])
        return Response('\ufeff'+arquivo.getvalue(),content_type='text/csv; charset=utf-8',headers={'Content-Disposition':f'attachment; filename="combo-{id_combo}-licencas.csv"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
    except Exception:
        current_app.logger.exception('Falha ao exportar licenças empresariais')
        return jsonify({'erro':'Não foi possível exportar as licenças.'}),500
