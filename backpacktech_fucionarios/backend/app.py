import os
import base64
import binascii
import io
import warnings
import re
import secrets
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from dotenv import load_dotenv
from flask import Flask, request, jsonify, session, Response, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_cors import CORS
from psycopg2.errors import UniqueViolation, ForeignKeyViolation

from database.database_funcionarios import (
    autenticar_credencial_admin,
    obter_usuario_admin_por_id,
    get_admin_db_cursor,
    buscar_telemetria_entregas_nosql,
    atualizar_telemetria_entrega_nosql,
    sincronizar_pedido_com_mongodb_admin,
    registrar_auditoria_nosql,
    consultar_auditoria_nosql
)

load_dotenv()

IS_PRODUCTION = bool(os.getenv("RENDER"))
FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

# Configuração da sessão
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = IS_PRODUCTION 
app.config["SESSION_COOKIE_NAME"] = "session_funcionarios"

if not app.config["SECRET_KEY"]:
    raise RuntimeError("Configure SECRET_KEY no arquivo .env")

# Comunicação com o frontend
CORS(
    app,
    origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500"
    ],
    supports_credentials=True
)

# ============================================================================
# SISTEMA DE HIERARQUIA — BACKPACK TECH (4 PATENTES)
# ============================================================================
CARGOS_VALIDOS = ("ADMINISTRADOR", "GERENTE", "FUNCIONARIO", "ATENDENTE")
STATUS_ENTREGA_VALIDOS = ("AGUARDANDO_LIBERACAO", "ENVIADA_EMAIL", "ATIVADA", "REVOGADA")

ROTULOS_CARGO = {
    "ADMINISTRADOR": "Administrador",
    "GERENTE": "Gerente",
    "FUNCIONARIO": "Funcionário",
    "ATENDENTE": "Atendente (Suporte)"
}

PERFIL_ACESSO_POR_CARGO = {
    "ADMINISTRADOR": {
        "pagina_inicial": "painel.html",
        "paginas_permitidas": [
            "painel.html",
            "produtos.html",
            "categorias.html",
            "fornecedores.html",
            "estoque.html",
            "pedidos.html",
            "combos.html",
            "clientes.html",
            "entregas.html",
            "funcionarios.html"
        ],
        "permissoes": {
            "painel": True,
            "produtos": True,
            "categorias": True,
            "fornecedores_ver": True,
            "fornecedores_gerenciar": True,
            "estoque": True,
            "pedidos": True,
            "combos_ver": True,
            "clientes": True,
            "entregas": True,
            "funcionarios_ver": True,
            "cargos_gerenciaveis": ["ADMINISTRADOR", "GERENTE", "FUNCIONARIO", "ATENDENTE"]
        }
    },
    "GERENTE": {
        "pagina_inicial": "painel.html",
        "paginas_permitidas": [
            "painel.html",
            "produtos.html",
            "categorias.html",
            "fornecedores.html",
            "estoque.html",
            "pedidos.html",
            "combos.html",
            "clientes.html",
            "entregas.html",
            "funcionarios.html"
        ],
        "permissoes": {
            "painel": True,
            "produtos": True,
            "categorias": True,
            "fornecedores_ver": True,
            "fornecedores_gerenciar": False,
            "estoque": True,
            "pedidos": True,
            "combos_ver": True,
            "clientes": True,
            "entregas": True,
            "funcionarios_ver": True,
            "cargos_gerenciaveis": ["FUNCIONARIO", "ATENDENTE"]
        }
    },
    "FUNCIONARIO": {
        "pagina_inicial": "produtos.html",
        "paginas_permitidas": [
            "produtos.html",
            "categorias.html",
            "pedidos.html",
            "combos.html",
            "clientes.html",
            "entregas.html"
        ],
        "permissoes": {
            "painel": False,
            "produtos": True,
            "categorias": True,
            "fornecedores_ver": False,
            "fornecedores_gerenciar": False,
            "estoque": False,
            "pedidos": True,
            "combos_ver": True,
            "clientes": True,
            "entregas": True,
            "funcionarios_ver": False,
            "cargos_gerenciaveis": []
        }
    },
    "ATENDENTE": {
        "pagina_inicial": None,
        "paginas_permitidas": [],
        "permissoes": {
            "painel": False,
            "produtos": False,
            "categorias": False,
            "fornecedores_ver": False,
            "fornecedores_gerenciar": False,
            "estoque": False,
            "pedidos": False,
            "combos_ver": False,
            "clientes": False,
            "entregas": False,
            "funcionarios_ver": False,
            "cargos_gerenciaveis": []
        }
    }
}


def _montar_ator_admin(usuario: dict = None, email_tentativa: str = "") -> dict:
    if isinstance(usuario, dict):
        return {
            "tipo": str(usuario.get("cargo") or "FUNCIONARIO").upper(),
            "id": str(usuario.get("id_admin") or ""),
            "nome": usuario.get("nome_completo") or usuario.get("nome") or "",
            "email": usuario.get("email") or "",
            "ip": request.headers.get("X-Forwarded-For", request.remote_addr),
            "user_agent": str(request.headers.get("User-Agent", ""))[:180]
        }
    return {
        "tipo": str(session.get("admin_cargo") or "ANONIMO").upper(),
        "id": str(session.get("admin_id") or ""),
        "nome": session.get("admin_nome") or "",
        "email": email_tentativa,
        "ip": request.headers.get("X-Forwarded-For", request.remote_addr),
        "user_agent": str(request.headers.get("User-Agent", ""))[:180]
    }


def _rota_atual() -> str:
    return f"{request.method} {request.path}"


def gerar_chave_esd(id_pedido: int, id_produto: int) -> str:
    """Gera chave digital única no padrão BackPack Tech ESD."""
    b1 = secrets.token_hex(2).upper()
    b2 = secrets.token_hex(2).upper()
    b3 = secrets.token_hex(2).upper()
    return f"BPT-{id_pedido:04d}-{id_produto:02d}-{b1}-{b2}-{b3}"


def parse_data_iso(valor):
    """Converte string YYYY-MM-DD em objeto date, ou None se vazio."""
    if valor is None or str(valor).strip() == "":
        return None
    texto = str(valor).strip()[:10]
    return date.fromisoformat(texto)


def montar_payload_usuario(usuario: dict) -> dict:
    cargo = str(usuario.get("cargo") or "FUNCIONARIO").upper()
    if cargo not in PERFIL_ACESSO_POR_CARGO:
        cargo = "FUNCIONARIO"
    perfil = PERFIL_ACESSO_POR_CARGO[cargo]
    return {
        "id": usuario["id_admin"],
        "nome": usuario["nome_completo"],
        "email": usuario["email"],
        "cargo": cargo,
        "cargo_label": ROTULOS_CARGO.get(cargo, cargo),
        "pagina_inicial": perfil["pagina_inicial"],
        "paginas_permitidas": perfil["paginas_permitidas"],
        "permissoes": perfil["permissoes"]
    }


def exigir_acesso(cargos_permitidos):
    """
    Valida a sessão e revalida o cargo e o status `ativo` diretamente no Supabase.
    Retorna `(usuario_dict, None)` quando autorizado ou `(None, (response, status_code))` quando negado.
    """
    admin_id = session.get("admin_id")
    if not admin_id:
        return None, (jsonify({"erro": "Funcionário não autenticado."}), 401)

    try:
        usuario = obter_usuario_admin_por_id(admin_id)
    except Exception:
        app.logger.exception("Erro ao validar sessão/hierarquia no banco")
        return None, (jsonify({"erro": "Não foi possível validar sua sessão."}), 500)

    if not usuario:
        session.clear()
        return None, (jsonify({"erro": "Sessão inválida ou usuário inativo. Faça login novamente."}), 401)

    cargo = str(usuario["cargo"]).upper()
    session["admin_nome"] = usuario["nome_completo"]
    session["admin_cargo"] = cargo

    if cargo == "ATENDENTE":
        session.clear()
        return None, (jsonify({
            "erro": "O perfil Atendente (Suporte) não possui acesso ao painel administrativo."
        }), 403)

    if cargo not in cargos_permitidos:
        return None, (jsonify({
            "erro": f"Acesso negado para o cargo {ROTULOS_CARGO.get(cargo, cargo)}."
        }), 403)

    return usuario, None




# ========================================
# CONSULTA ANALÍTICA DE AUDITORIA NO MONGODB (ADM E GERENTE)
# ========================================

@app.route("/api/admin/auditoria-nosql", methods=["GET"])
def consultar_logs_auditoria_nosql():
    _, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE"))
    if erro:
        return erro

    try:
        resultado = consultar_auditoria_nosql(
            limite=request.args.get("limite", 50, type=int),
            entidade=request.args.get("entidade"),
            operacao=request.args.get("operacao"),
            origem=request.args.get("origem")
        )
        return jsonify(resultado), 200
    except Exception:
        app.logger.exception("Erro ao consultar auditoria no MongoDB")
        return jsonify({"erro": "Não foi possível consultar a auditoria no MongoDB."}), 500


# ========================================
# LOGIN REAL DOS FUNCIONÁRIOS (COM HIERARQUIA)
# ========================================

@app.route("/api/login", methods=["POST"])
def login_funcionario():
    dados = request.get_json(silent=True) or {}

    email = str(dados.get("email") or "").strip()
    senha = dados.get("senha")

    if not email or not isinstance(senha, str) or not senha:
        return jsonify({"erro": "Informe o e-mail e a senha."}), 400

    try:
        funcionario = autenticar_credencial_admin(email, senha)

        if not funcionario:
            registrar_auditoria_nosql(
                entidade_sql="acesso_admin",
                operacao="LOGIN_FALHA",
                id_registro=email,
                ator=_montar_ator_admin(email_tentativa=email),
                rota_api=_rota_atual(),
                resumo=f"Tentativa de login administrativo com falha para '{email}'"
            )
            return jsonify({"erro": "E-mail ou senha incorretos."}), 401

        cargo = str(funcionario.get("cargo") or "FUNCIONARIO").upper()

        if cargo == "ATENDENTE":
            registrar_auditoria_nosql(
                entidade_sql="acesso_admin",
                operacao="LOGIN_BLOQUEADO",
                id_registro=funcionario["id_admin"],
                ator=_montar_ator_admin(funcionario),
                rota_api=_rota_atual(),
                resumo=f"Login bloqueado no painel para Atendente (Suporte): {funcionario['nome_completo']}"
            )
            return jsonify({
                "erro": "Seu perfil (Atendente / Suporte) não possui acesso ao painel administrativo."
            }), 403

        session.clear()
        session["admin_id"] = funcionario["id_admin"]
        session["admin_nome"] = funcionario["nome_completo"]
        session["admin_cargo"] = cargo

        registrar_auditoria_nosql(
            entidade_sql="acesso_admin",
            operacao="LOGIN_SUCESSO",
            id_registro=funcionario["id_admin"],
            ator=_montar_ator_admin(funcionario),
            rota_api=_rota_atual(),
            resumo=f"{ROTULOS_CARGO.get(cargo, cargo)} {funcionario['nome_completo']} entrou no painel"
        )

        return jsonify({
            "mensagem": "Login realizado com sucesso!",
            "funcionario": montar_payload_usuario(funcionario)
        }), 200

    except Exception as erro:
        app.logger.error("Falha no login administrativo: %s", type(erro).__name__)
        return jsonify({"erro": "Não foi possível realizar o login."}), 500


# ========================================
# VERIFICAR SESSÃO E HIERARQUIA DO FUNCIONÁRIO
# ========================================

@app.route("/api/sessao", methods=["GET"])
def verificar_sessao():
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    return jsonify({
        "autenticado": True,
        "funcionario": montar_payload_usuario(usuario)
    }), 200


# ========================================
# LOGOUT DOS FUNCIONÁRIOS
# ========================================

@app.route("/api/logout", methods=["POST"])
def logout_funcionario():
    if session.get("admin_id"):
        registrar_auditoria_nosql(
            entidade_sql="acesso_admin",
            operacao="LOGOUT",
            id_registro=session.get("admin_id"),
            ator=_montar_ator_admin(),
            rota_api=_rota_atual(),
            resumo=f"Colaborador {session.get('admin_nome', '')} encerrou a sessão no painel"
        )
    session.clear()
    return jsonify({"mensagem": "Logout realizado com sucesso!"}), 200


# ========================================
# CRUD PRODUTOS (ADM, GERENTE, FUNCIONÁRIO)
# ========================================

# BPT ETAPA 3 — imagens de produto (JPEG normalizado no servidor)
def _validar_imagem_produto(dados):
    if "imagem_base64" not in dados:
        return False, None
    valor = dados["imagem_base64"]
    if valor is None:
        return True, None
    if not isinstance(valor, str) or len(valor) > 7_000_000:
        raise ValueError("A foto deve ter no máximo 5 MB.")
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise RuntimeError("Instale Pillow no backend dos funcionários.")
    try:
        bruto = base64.b64decode(valor, validate=True)
        if not bruto or len(bruto) > 5 * 1024 * 1024:
            raise ValueError()
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(bruto)) as foto:
                if foto.format not in ("JPEG", "PNG", "WEBP") or foto.width * foto.height > 20_000_000:
                    raise ValueError()
                foto = ImageOps.exif_transpose(foto)
                foto.thumbnail((1200, 1200))
                rgba = foto.convert("RGBA")
                fundo = Image.new("RGB", rgba.size, "white")
                fundo.paste(rgba, mask=rgba.getchannel("A"))
                saida = io.BytesIO()
                fundo.save(saida, format="JPEG", quality=82, optimize=True)
                imagem = saida.getvalue()
                if len(imagem) > 2 * 1024 * 1024:
                    raise ValueError()
                return True, imagem
    except (ValueError, OSError, binascii.Error, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValueError("Foto inválida. Use JPG, PNG ou WebP, até 5 MB e 20 megapixels.") from None


@app.route("/api/admin/produtos/<int:id_produto>/imagem", methods=["GET"])
def imagem_produto_admin(id_produto):
    _, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro
    with get_admin_db_cursor() as cursor:
        cursor.execute("SELECT imagem_jpeg FROM public.produto WHERE id_produto = %s", (id_produto,))
        registro = cursor.fetchone()
    if not registro or registro["imagem_jpeg"] is None:
        return jsonify({"erro": "Foto não encontrada."}), 404
    return Response(bytes(registro["imagem_jpeg"]), mimetype="image/jpeg", headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@app.route("/api/admin/produtos", methods=["GET"])
def listar_produtos_admin():
    _, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    try:
        with get_admin_db_cursor() as cursor:
            cursor.execute("""
                SELECT
                    p.id_produto,
                    p.id_categoria,
                    p.id_fornecedor,
                    p.nome,
                    p.descricao,
                    p.preco,
                    p.ativo,
                    (p.imagem_jpeg IS NOT NULL) AS tem_imagem,
                    COALESCE(e.quantidade, 0) AS quantidade
                FROM public.produto AS p
                LEFT JOIN public.estoque AS e
                    ON e.id_produto = p.id_produto
                ORDER BY p.id_produto
            """)
            registros = cursor.fetchall()

        produtos = [
            {
                "id": produto["id_produto"],
                "id_categoria": produto["id_categoria"],
                "id_fornecedor": produto["id_fornecedor"],
                "nome": produto["nome"],
                "descricao": produto["descricao"] or "",
                "preco": str(produto["preco"]),
                "ativo": produto["ativo"],
                "quantidade": produto["quantidade"],
                "tem_imagem": produto["tem_imagem"]
            }
            for produto in registros
        ]

        return jsonify({"produtos": produtos}), 200

    except Exception:
        app.logger.exception("Erro ao listar produtos")
        return jsonify({"erro": "Não foi possível carregar os produtos."}), 500


@app.route("/api/admin/produtos", methods=["POST"])
def cadastrar_produto_admin():
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    if request.content_length is not None and request.content_length > 7_100_000:
        return jsonify({"erro": "Arquivo muito grande."}), 413
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"erro": "Dados inválidos."}), 400

    try:
        alterar_imagem, imagem = _validar_imagem_produto(dados)
    except ValueError as exc:
        return jsonify({"erro": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"erro": str(exc)}), 500

    nome = str(dados.get("nome") or "").strip()
    descricao = str(dados.get("descricao") or "").strip()
    id_categoria = dados.get("id_categoria")
    id_fornecedor = dados.get("id_fornecedor")

    try:
        preco = Decimal(str(dados.get("preco")))
        if (
            not nome
            or type(id_categoria) is not int
            or type(id_fornecedor) is not int
            or id_categoria <= 0
            or id_fornecedor <= 0
            or not preco.is_finite()
            or preco <= 0
        ):
            raise ValueError("Dados inválidos")
        preco = preco.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError, TypeError):
        return jsonify({"erro": "Verifique nome, categoria, fornecedor e preço."}), 400

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                INSERT INTO public.produto (
                    id_categoria,
                    id_fornecedor,
                    nome,
                    descricao,
                    preco,
                    ativo
                )
                VALUES (%s, %s, %s, %s, %s, TRUE)
                RETURNING id_produto, id_categoria, id_fornecedor, nome, descricao, preco, ativo
            """, (id_categoria, id_fornecedor, nome, descricao, preco))

            criado = dict(cursor.fetchone())
            id_produto = criado["id_produto"]
            if alterar_imagem and imagem is not None:
                cursor.execute("UPDATE public.produto SET imagem_jpeg = %s WHERE id_produto = %s", (imagem, id_produto))

            cursor.execute("""
                INSERT INTO public.estoque (id_produto, quantidade, minimo)
                VALUES (%s, 0, 5)
                ON CONFLICT (id_produto) DO NOTHING
            """, (id_produto,))

        registrar_auditoria_nosql(
            entidade_sql="produto",
            operacao="INSERT",
            id_registro=id_produto,
            ator=_montar_ator_admin(usuario),
            depois=criado,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} cadastrou o produto '{nome}' (R$ {preco})",
            metadados={"estoque_inicial_criado": {"quantidade": 0, "minimo": 5}, "foto_cadastrada": imagem is not None}
        )

        return jsonify({
            "mensagem": "Produto cadastrado com sucesso!",
            "id_produto": id_produto
        }), 201

    except Exception:
        app.logger.exception("Erro ao cadastrar produto")
        return jsonify({"erro": "Não foi possível cadastrar o produto."}), 500


@app.route("/api/admin/produtos/<int:id_produto>", methods=["PUT"])
def editar_produto_admin(id_produto):
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    if request.content_length is not None and request.content_length > 7_100_000:
        return jsonify({"erro": "Arquivo muito grande."}), 413
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"erro": "Dados inválidos."}), 400

    try:
        alterar_imagem, imagem = _validar_imagem_produto(dados)
    except ValueError as exc:
        return jsonify({"erro": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"erro": str(exc)}), 500

    nome = str(dados.get("nome") or "").strip()
    descricao = str(dados.get("descricao") or "").strip()
    id_categoria = dados.get("id_categoria")
    id_fornecedor = dados.get("id_fornecedor")

    try:
        preco = Decimal(str(dados.get("preco")))
        if (
            not nome
            or len(nome) > 100
            or type(id_categoria) is not int
            or type(id_fornecedor) is not int
            or id_categoria <= 0
            or id_fornecedor <= 0
            or not preco.is_finite()
            or preco <= 0
        ):
            raise ValueError("Dados inválidos")
        preco = preco.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError, TypeError):
        return jsonify({"erro": "Verifique os dados do produto."}), 400

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT id_produto, id_categoria, id_fornecedor, nome, COALESCE(descricao, '') AS descricao, preco, ativo
                FROM public.produto
                WHERE id_produto = %s
            """, (id_produto,))
            anterior = cursor.fetchone()
            if not anterior:
                return jsonify({"erro": "Produto não encontrado."}), 404
            antes = dict(anterior)

            cursor.execute("""
                UPDATE public.produto
                SET
                    nome = %s,
                    descricao = %s,
                    id_categoria = %s,
                    id_fornecedor = %s,
                    preco = %s
                WHERE id_produto = %s
                RETURNING id_produto, id_categoria, id_fornecedor, nome, COALESCE(descricao, '') AS descricao, preco, ativo
            """, (nome, descricao, id_categoria, id_fornecedor, preco, id_produto))

            depois = dict(cursor.fetchone())
            if alterar_imagem:
                cursor.execute("UPDATE public.produto SET imagem_jpeg = %s WHERE id_produto = %s", (imagem, id_produto))

        registrar_auditoria_nosql(
            entidade_sql="produto",
            operacao="UPDATE",
            id_registro=id_produto,
            ator=_montar_ator_admin(usuario),
            antes=antes,
            depois=depois,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} atualizou o produto #{id_produto} ('{nome}')",
            metadados={"foto": ("removida" if imagem is None else "atualizada") if alterar_imagem else "mantida"}
        )

        return jsonify({
            "mensagem": "Produto atualizado com sucesso!",
            "id_produto": id_produto
        }), 200

    except Exception:
        app.logger.exception("Erro ao editar produto")
        return jsonify({"erro": "Não foi possível atualizar o produto."}), 500


@app.route("/api/admin/produtos/<int:id_produto>/status", methods=["PATCH"])
def alterar_status_produto(id_produto):
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    dados = request.get_json(silent=True)
    if not isinstance(dados, dict) or type(dados.get("ativo")) is not bool:
        return jsonify({"erro": "Informe um status válido (true ou false)."}), 400

    novo_status = dados["ativo"]

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute(
                "SELECT id_produto, nome, ativo FROM public.produto WHERE id_produto = %s",
                (id_produto,)
            )
            anterior = cursor.fetchone()
            if not anterior:
                return jsonify({"erro": "Produto não encontrado."}), 404
            antes = dict(anterior)

            cursor.execute("""
                UPDATE public.produto
                SET ativo = %s
                WHERE id_produto = %s
                RETURNING id_produto, nome, ativo
            """, (novo_status, id_produto))

            produto = dict(cursor.fetchone())

        registrar_auditoria_nosql(
            entidade_sql="produto",
            operacao="STATUS_CHANGE",
            id_registro=id_produto,
            ator=_montar_ator_admin(usuario),
            antes=antes,
            depois=produto,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} {'reativou' if novo_status else 'desativou'} o produto '{produto['nome']}'"
        )

        return jsonify({
            "mensagem": (
                "Produto ativado com sucesso!"
                if novo_status
                else "Produto desativado com sucesso!"
            ),
            "produto": produto
        }), 200

    except Exception:
        app.logger.exception("Erro ao alterar status do produto")
        return jsonify({"erro": "Não foi possível alterar o status."}), 500


# ========================================
# PEDIDOS — LISTAR E ATUALIZAR EM CASCATA (ACID + ESTOQUE + ENTREGA + MONGODB)
# ========================================

@app.route("/api/admin/pedidos", methods=["GET"])
def listar_pedidos_admin():
    _, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    try:
        with get_admin_db_cursor() as cursor:
            cursor.execute("""
                SELECT
                    p.id_pedido,
                    p.data_pedido,
                    p.status,
                    p.total,
                    c.nome AS cliente,
                    (SELECT ce.id_combo FROM public.combo_empresarial ce WHERE ce.id_pedido=p.id_pedido) AS id_combo
                FROM public.pedido p
                LEFT JOIN public.cliente c
                    ON c.cpf_cliente = p.cpf_cliente
                ORDER BY p.data_pedido DESC NULLS LAST, p.id_pedido DESC
            """)
            registros = cursor.fetchall()
            ids = [registro["id_pedido"] for registro in registros]
            itens_por_pedido = {id_pedido: [] for id_pedido in ids}

            if ids:
                cursor.execute("""
                    SELECT
                        ip.id_pedido,
                        pr.nome AS produto,
                        ip.quantidade,
                        ip.preco_unitario
                    FROM public.item_pedido ip
                    JOIN public.produto pr
                        ON pr.id_produto = ip.id_produto
                    WHERE ip.id_pedido = ANY(%s)
                    ORDER BY ip.id_pedido, ip.id_produto
                """, (ids,))
                for item in cursor.fetchall():
                    itens_por_pedido[item["id_pedido"]].append({
                        "nome": item["produto"],
                        "quantidade": item["quantidade"],
                        "preco_unitario": str(item["preco_unitario"])
                    })

        pedidos = []
        for registro in registros:
            id_pedido = registro["id_pedido"]
            pedidos.append({
                "id": id_pedido,
                "cliente": registro["cliente"] or "Cliente não identificado",
                "data": registro["data_pedido"].isoformat() if registro["data_pedido"] else None,
                "status": registro["status"],
                "total": str(registro["total"]),
                "id_combo": str(registro["id_combo"]) if registro["id_combo"] is not None else None,
                "produtos": itens_por_pedido[id_pedido]
            })

        return jsonify({"pedidos": pedidos}), 200

    except Exception:
        app.logger.exception("Erro ao listar pedidos administrativos")
        return jsonify({"erro": "Não foi possível carregar os pedidos."}), 500


@app.route("/api/admin/pedidos/<int:id_pedido>/status", methods=["PATCH"])
def atualizar_status_pedido_admin(id_pedido):
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"erro": "Envie os dados do pedido."}), 400

    novo_status = dados.get("status")
    status_permitidos = {"PENDENTE", "PAGO", "CONCLUIDO", "CANCELADO"}
    if not isinstance(novo_status, str) or novo_status not in status_permitidos:
        return jsonify({"erro": "Status inválido."}), 400

    responsavel = usuario["nome_completo"]
    estornos_estoque = []
    entregas_afetadas = 0

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT id_pedido, status, total, cpf_cliente
                FROM public.pedido
                WHERE id_pedido = %s
                FOR UPDATE
            """, (id_pedido,))
            pedido_atual = cursor.fetchone()

            if not pedido_atual:
                return jsonify({"erro": "Pedido não encontrado."}), 404

            # ETAPA 4.7 — bloqueio temporário do fluxo comum; entregas em volume na etapa 4.8.
            cursor.execute('SELECT id_combo FROM public.combo_empresarial WHERE id_pedido=%s', (id_pedido,))
            if cursor.fetchone():
                return jsonify({'erro':'Pedido empresarial. Acompanhe o pagamento e as entregas em volume pela aba Combos.'}),409
            status_anterior = str(pedido_atual["status"] or "").upper()

            cursor.execute("""
                UPDATE public.pedido
                SET status = %s
                WHERE id_pedido = %s
                RETURNING id_pedido, status
            """, (novo_status, id_pedido))
            alterado = dict(cursor.fetchone())

            if novo_status in ("PAGO", "CONCLUIDO"):
                cursor.execute("""
                    SELECT id_pagamento
                    FROM public.pagamento
                    WHERE id_pedido = %s
                    ORDER BY id_pagamento DESC
                    LIMIT 1
                """, (id_pedido,))
                pag = cursor.fetchone()

                if pag:
                    cursor.execute("""
                        UPDATE public.pagamento
                        SET status = 'APROVADO',
                            data_pagamento = CURRENT_DATE
                        WHERE id_pagamento = %s
                    """, (pag["id_pagamento"],))
                elif Decimal(str(pedido_atual["total"] or 0)) > 0:
                    cursor.execute("""
                        INSERT INTO public.pagamento (id_pedido, metodo, status, valor, data_pagamento)
                        VALUES (%s, 'PIX', 'APROVADO', %s, CURRENT_DATE)
                    """, (id_pedido, pedido_atual["total"]))

                cursor.execute("""
                    SELECT ip.id_produto
                    FROM public.item_pedido ip
                    LEFT JOIN public.entrega e
                        ON e.id_pedido = ip.id_pedido
                       AND e.id_produto = ip.id_produto
                    WHERE ip.id_pedido = %s
                      AND e.id_entrega IS NULL
                """, (id_pedido,))
                for item in cursor.fetchall():
                    pid = item["id_produto"]
                    chave_esd = gerar_chave_esd(id_pedido, pid)
                    link_dl = f"https://downloads.backpacktech.com.br/software/{pid}"
                    status_ent_novo = "ENVIADA_EMAIL" if novo_status == "CONCLUIDO" else "AGUARDANDO_LIBERACAO"
                    data_lib_novo = date.today() if novo_status == "CONCLUIDO" else None
                    cursor.execute("""
                        INSERT INTO public.entrega
                            (id_pedido, id_produto, chave_ativacao, link_download, data_liberacao, status)
                        VALUES (%s, %s, %s, %s, %s, %s)
                    """, (id_pedido, pid, chave_esd, link_dl, data_lib_novo, status_ent_novo))
                    entregas_afetadas += 1

                if novo_status == "CONCLUIDO":
                    cursor.execute("""
                        UPDATE public.entrega
                        SET status = 'ENVIADA_EMAIL',
                            data_liberacao = COALESCE(data_liberacao, CURRENT_DATE)
                        WHERE id_pedido = %s
                          AND status = 'AGUARDANDO_LIBERACAO'
                    """, (id_pedido,))
                    entregas_afetadas += cursor.rowcount

            elif novo_status == "CANCELADO":
                if status_anterior != "CANCELADO":
                    cursor.execute(
                        "SELECT EXISTS (SELECT 1 FROM public.entrega WHERE id_pedido = %s) AS tem_entrega",
                        (id_pedido,)
                    )
                    if cursor.fetchone()["tem_entrega"]:
                        cursor.execute("""
                            SELECT id_produto, quantidade
                            FROM public.item_pedido
                            WHERE id_pedido = %s
                            ORDER BY id_produto
                        """, (id_pedido,))
                        for item in cursor.fetchall():
                            cursor.execute("""
                                UPDATE public.estoque
                                SET quantidade = quantidade + %s
                                WHERE id_produto = %s
                                RETURNING quantidade
                            """, (item["quantidade"], item["id_produto"]))
                            saldo_row = cursor.fetchone()
                            estornos_estoque.append({
                                "id_produto": item["id_produto"],
                                "delta": int(item["quantidade"]),
                                "saldo_depois": int(saldo_row["quantidade"]) if saldo_row else None
                            })

                cursor.execute("""
                    UPDATE public.pagamento
                    SET status = CASE
                        WHEN status = 'APROVADO' THEN 'ESTORNADO'
                        ELSE 'RECUSADO'
                    END
                    WHERE id_pedido = %s
                """, (id_pedido,))

                cursor.execute("""
                    UPDATE public.entrega
                    SET status = 'REVOGADA'
                    WHERE id_pedido = %s
                """, (id_pedido,))
                entregas_afetadas = cursor.rowcount

            elif novo_status == "PENDENTE":
                cursor.execute("""
                    UPDATE public.pagamento
                    SET status = 'AGUARDANDO'
                    WHERE id_pedido = %s
                """, (id_pedido,))

                cursor.execute("""
                    UPDATE public.entrega
                    SET status = 'AGUARDANDO_LIBERACAO'
                    WHERE id_pedido = %s
                      AND status = 'REVOGADA'
                """, (id_pedido,))
                entregas_afetadas = cursor.rowcount

        try:
            extras = {
                "status_pedido_sql": novo_status,
                "responsavel_liberacao": responsavel,
                "ultima_atualizacao_admin_em": datetime.now(timezone.utc).isoformat()
            }
            sincronizar_pedido_com_mongodb_admin(id_pedido, extras_nosql=extras)
        except Exception as erro_nosql:
            app.logger.warning(
                "Pedido #%s atualizado no Supabase, aviso na ponte MongoDB: %s",
                id_pedido,
                erro_nosql
            )

        ator = _montar_ator_admin(usuario)
        registrar_auditoria_nosql(
            entidade_sql="pedido",
            operacao="STATUS_CHANGE",
            id_registro=id_pedido,
            ator=ator,
            antes={"status": status_anterior, "total": float(pedido_atual["total"] or 0)},
            depois={"status": novo_status, "total": float(pedido_atual["total"] or 0)},
            rota_api=_rota_atual(),
            resumo=f"{responsavel} alterou pedido #{id_pedido} de {status_anterior} para {novo_status}",
            metadados={
                "cpf_cliente": pedido_atual["cpf_cliente"],
                "entregas_afetadas": entregas_afetadas,
                "estornos_estoque": estornos_estoque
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
                resumo=f"Estorno de estoque (+{est['delta']} un.) pelo cancelamento administrativo do pedido #{id_pedido}",
                metadados={"id_pedido": id_pedido, "motivo": "CANCELAMENTO_ADMIN", "delta": est["delta"]}
            )

        return jsonify({
            "mensagem": "Status do pedido e licenças sincronizados com sucesso!",
            "pedido": alterado
        }), 200

    except Exception:
        app.logger.exception("Erro ao atualizar status do pedido")
        return jsonify({"erro": "Não foi possível atualizar o status."}), 500


# ========================================
# ENTREGAS DIGITAIS ESD — SUPABASE + TELEMETRIA MONGODB
# ========================================

@app.route("/api/admin/entregas", methods=["GET"])
def listar_entregas_admin():
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    try:
        with get_admin_db_cursor() as cursor:
            cursor.execute("""
                SELECT
                    e.id_entrega,
                    e.unidade_combo,
                    (SELECT ce.id_combo FROM public.combo_empresarial ce WHERE ce.id_pedido=e.id_pedido) AS id_combo,
                    e.id_pedido,
                    e.id_produto,
                    e.chave_ativacao,
                    e.link_download,
                    e.data_liberacao,
                    e.data_expiracao,
                    e.status AS status_entrega,
                    ped.status AS status_pedido,
                    ped.data_pedido,
                    COALESCE(c.nome, 'Cliente não identificado') AS cliente_nome,
                    COALESCE(c.email, '') AS cliente_email,
                    COALESCE(pr.nome, 'Software #' || e.id_produto::text) AS produto_nome
                FROM public.entrega e
                JOIN public.pedido ped
                    ON ped.id_pedido = e.id_pedido
                LEFT JOIN public.cliente c
                    ON c.cpf_cliente = ped.cpf_cliente
                LEFT JOIN public.produto pr
                    ON pr.id_produto = e.id_produto
                ORDER BY
                    CASE e.status
                        WHEN 'AGUARDANDO_LIBERACAO' THEN 1
                        WHEN 'ENVIADA_EMAIL' THEN 2
                        WHEN 'ATIVADA' THEN 3
                        WHEN 'REVOGADA' THEN 4
                        ELSE 5
                    END,
                    e.id_entrega DESC
            """)
            registros = cursor.fetchall()

            cursor.execute("""
                SELECT nome
                FROM public.acesso_admin
                WHERE ativo IS TRUE
                  AND COALESCE(UPPER(cargo), 'FUNCIONARIO') IN ('ADMINISTRADOR', 'GERENTE', 'FUNCIONARIO')
                ORDER BY nome ASC
            """)
            responsaveis = [r["nome"] for r in cursor.fetchall()]

        ids_entrega = [r["id_entrega"] for r in registros]
        telemetria_mongo = buscar_telemetria_entregas_nosql(ids_entrega)

        entregas = []
        for r in registros:
            tel = telemetria_mongo.get(r["id_entrega"], {})
            entregas.append({
                "id_entrega": r["id_entrega"],
                "unidade_combo": r["unidade_combo"],
                "id_combo": str(r["id_combo"]) if r["id_combo"] is not None else None,
                "id_pedido": r["id_pedido"],
                "id_produto": r["id_produto"],
                "cliente": r["cliente_nome"],
                "cliente_email": r["cliente_email"],
                "produto": r["produto_nome"],
                "chave_ativacao": r["chave_ativacao"],
                "link_download": r["link_download"],
                "data_liberacao": r["data_liberacao"].isoformat() if r["data_liberacao"] else None,
                "data_expiracao": r["data_expiracao"].isoformat() if r["data_expiracao"] else None,
                "status": r["status_entrega"],
                "status_pedido": r["status_pedido"],
                "data_pedido": r["data_pedido"].isoformat() if r["data_pedido"] else None,
                "responsavel": tel.get("responsavel_liberacao") or "",
                "tentativas_ativacao": tel.get("tentativas_ativacao", 0),
                "ultima_ativacao_em": tel.get("ultima_ativacao_em") or ""
            })

        return jsonify({
            "usuario_atual": usuario["nome_completo"],
            "responsaveis": responsaveis,
            "entregas": entregas
        }), 200

    except Exception:
        app.logger.exception("Erro ao listar entregas digitais")
        return jsonify({"erro": "Não foi possível carregar as entregas digitais."}), 500


@app.route("/api/admin/entregas/<int:id_entrega>", methods=["PUT"])
def atualizar_entrega_admin(id_entrega):
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"erro": "Dados inválidos."}), 400

    novo_status = str(dados.get("status") or "").strip().upper()
    if novo_status not in STATUS_ENTREGA_VALIDOS:
        return jsonify({
            "erro": "Status inválido. Use AGUARDANDO_LIBERACAO, ENVIADA_EMAIL, ATIVADA ou REVOGADA."
        }), 400

    chave_informada = dados.get("chave_ativacao")
    link_informado = dados.get("link_download")
    responsavel = str(dados.get("responsavel") or usuario["nome_completo"]).strip()[:120]

    try:
        data_liberacao = parse_data_iso(dados.get("data_liberacao"))
        data_expiracao = parse_data_iso(dados.get("data_expiracao"))
    except ValueError:
        return jsonify({"erro": "Data de liberação ou expiração inválida (use AAAA-MM-DD)."}), 400

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT
                    e.id_entrega,
                    e.id_pedido,
                    e.id_produto,
                    e.chave_ativacao,
                    e.link_download,
                    e.data_liberacao,
                    e.data_expiracao,
                    e.status AS status_entrega,
                    ped.status AS status_pedido
                FROM public.entrega e
                JOIN public.pedido ped
                    ON ped.id_pedido = e.id_pedido
                WHERE e.id_entrega = %s
                FOR UPDATE OF e
            """, (id_entrega,))
            atual = cursor.fetchone()

            if not atual:
                return jsonify({"erro": "Entrega digital não encontrada."}), 404

            # ETAPA 4.8 — impedir liberação individual ou mudança de chaves empresariais.
            cursor.execute('SELECT id_combo FROM public.combo_empresarial WHERE id_pedido=%s',(atual['id_pedido'],))
            if cursor.fetchone():
                return jsonify({'erro':'Gerencie as entregas empresariais pela aba Combos.'}),409

            antes = {
                "chave_ativacao": atual["chave_ativacao"],
                "link_download": atual["link_download"],
                "data_liberacao": atual["data_liberacao"],
                "data_expiracao": atual["data_expiracao"],
                "status": atual["status_entrega"]
            }

            status_pedido = str(atual["status_pedido"] or "").upper()

            if novo_status in ("ENVIADA_EMAIL", "ATIVADA") and status_pedido not in ("PAGO", "CONCLUIDO"):
                return jsonify({
                    "erro": f"O pedido #{atual['id_pedido']} está com status '{status_pedido}'. Confirme o pagamento antes de liberar a licença."
                }), 409

            chave_final = (
                str(chave_informada).strip()
                if chave_informada is not None and str(chave_informada).strip()
                else atual["chave_ativacao"]
            )
            link_final = (
                str(link_informado).strip()
                if link_informado is not None and str(link_informado).strip()
                else atual["link_download"]
            )

            if len(chave_final) > 120:
                return jsonify({"erro": "Chave de ativação muito longa (máximo 120 caracteres)."}), 400

            if not re.match(r"^https?://", link_final, re.IGNORECASE):
                return jsonify({"erro": "O link de download deve começar com http:// ou https://."}), 400

            if "data_liberacao" not in dados:
                data_liberacao = atual["data_liberacao"]
            if novo_status in ("ENVIADA_EMAIL", "ATIVADA") and data_liberacao is None:
                data_liberacao = date.today()

            if "data_expiracao" not in dados:
                data_expiracao = atual["data_expiracao"]

            if data_expiracao is not None:
                if data_liberacao is None:
                    return jsonify({
                        "erro": "Informe a data de liberação antes de definir uma data de expiração."
                    }), 400
                if data_expiracao < data_liberacao:
                    return jsonify({
                        "erro": "A data de expiração não pode ser anterior à data de liberação."
                    }), 400

            cursor.execute("""
                UPDATE public.entrega
                SET
                    chave_ativacao = %s,
                    link_download = %s,
                    data_liberacao = %s,
                    data_expiracao = %s,
                    status = %s
                WHERE id_entrega = %s
                RETURNING id_entrega, id_pedido, status, data_liberacao, data_expiracao
            """, (
                chave_final,
                link_final,
                data_liberacao,
                data_expiracao,
                novo_status,
                id_entrega
            ))
            entrega_atualizada = cursor.fetchone()
            id_pedido = entrega_atualizada["id_pedido"]

            pedido_concluido_auto = False
            if novo_status in ("ENVIADA_EMAIL", "ATIVADA") and status_pedido == "PAGO":
                cursor.execute("""
                    SELECT COUNT(*) AS pendentes
                    FROM public.entrega
                    WHERE id_pedido = %s
                      AND status NOT IN ('ENVIADA_EMAIL', 'ATIVADA')
                """, (id_pedido,))
                if cursor.fetchone()["pendentes"] == 0:
                    cursor.execute("""
                        UPDATE public.pedido
                        SET status = 'CONCLUIDO'
                        WHERE id_pedido = %s
                    """, (id_pedido,))
                    pedido_concluido_auto = True

        try:
            sincronizar_pedido_com_mongodb_admin(
                id_pedido,
                extras_nosql={
                    "status_pedido_sql": "CONCLUIDO" if pedido_concluido_auto else status_pedido
                }
            )
            atualizar_telemetria_entrega_nosql(
                id_entrega_sql=id_entrega,
                novo_status_sql=novo_status,
                responsavel=responsavel,
                extras={
                    "chave_ativacao": chave_final,
                    "link_download": link_final
                }
            )
        except Exception as erro_nosql:
            app.logger.warning(
                "Entrega #%s salva no Supabase, aviso ao sincronizar MongoDB: %s",
                id_entrega,
                erro_nosql
            )

        depois = {
            "chave_ativacao": chave_final,
            "link_download": link_final,
            "data_liberacao": data_liberacao,
            "data_expiracao": data_expiracao,
            "status": novo_status
        }
        registrar_auditoria_nosql(
            entidade_sql="entrega",
            operacao="UPDATE",
            id_registro=id_entrega,
            ator=_montar_ator_admin(usuario),
            antes=antes,
            depois=depois,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} atualizou entrega ESD #{id_entrega} (pedido #{id_pedido}) para {novo_status}",
            metadados={
                "id_pedido": id_pedido,
                "id_produto": atual["id_produto"],
                "responsavel_atribuido": responsavel,
                "pedido_concluido_automaticamente": pedido_concluido_auto
            }
        )

        msg = (
            f"Entrega #{id_entrega} liberada e pedido #{id_pedido} marcado como CONCLUÍDO!"
            if pedido_concluido_auto
            else f"Entrega #{id_entrega} atualizada e sincronizada com sucesso!"
        )

        return jsonify({
            "mensagem": msg,
            "entrega": {
                "id_entrega": entrega_atualizada["id_entrega"],
                "id_pedido": id_pedido,
                "status": entrega_atualizada["status"],
                "data_liberacao": (
                    entrega_atualizada["data_liberacao"].isoformat()
                    if entrega_atualizada["data_liberacao"] else None
                ),
                "data_expiracao": (
                    entrega_atualizada["data_expiracao"].isoformat()
                    if entrega_atualizada["data_expiracao"] else None
                ),
                "responsavel": responsavel
            }
        }), 200

    except Exception:
        app.logger.exception("Erro ao atualizar entrega digital")
        return jsonify({"erro": "Não foi possível atualizar a entrega digital."}), 500


# ========================================
# CLIENTES (ADM, GERENTE, FUNCIONÁRIO)
# ========================================

@app.route("/api/admin/clientes", methods=["GET"])
def listar_clientes_admin():
    _, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    try:
        with get_admin_db_cursor() as cursor:
            cursor.execute("""
                SELECT cpf_cliente, nome, email, telefone
                FROM public.cliente
                ORDER BY nome ASC, cpf_cliente ASC
            """)
            registros = cursor.fetchall()

        clientes = [
            {
                "cpf": registro["cpf_cliente"],
                "nome": registro["nome"],
                "email": registro["email"],
                "telefone": registro["telefone"] or ""
            }
            for registro in registros
        ]
        return jsonify({"clientes": clientes}), 200

    except Exception:
        app.logger.exception("Erro ao consultar clientes administrativos")
        return jsonify({"erro": "Não foi possível carregar os clientes."}), 500


@app.route("/api/admin/clientes/<cpf>", methods=["PUT"])
def editar_cliente_admin(cpf):
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"erro": "Dados inválidos."}), 400

    if len(cpf) != 11 or not cpf.isdigit():
        return jsonify({"erro": "CPF inválido."}), 400

    nome = dados.get("nome")
    email = dados.get("email")
    telefone = dados.get("telefone", "")
    if not isinstance(nome, str) or not isinstance(email, str) or not isinstance(telefone, str):
        return jsonify({"erro": "Preencha os campos corretamente."}), 400

    nome = nome.strip()
    email = email.strip().lower()
    telefone = "".join(c for c in telefone if c.isdigit())

    if not nome or len(nome) > 255:
        return jsonify({"erro": "Informe um nome de até 255 caracteres."}), 400
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify({"erro": "Informe um e-mail válido."}), 400
    if telefone and not (10 <= len(telefone) <= 13):
        return jsonify({"erro": "Telefone deve ter entre 10 e 13 dígitos."}), 400

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT cpf_cliente, nome, email, COALESCE(telefone, '') AS telefone
                FROM public.cliente
                WHERE cpf_cliente = %s
            """, (cpf,))
            anterior = cursor.fetchone()
            if anterior is None:
                return jsonify({"erro": "Cliente não encontrado."}), 404
            antes = dict(anterior)

            cursor.execute("""
                UPDATE public.cliente
                SET nome = %s, email = %s, telefone = %s
                WHERE cpf_cliente = %s
                RETURNING cpf_cliente, nome, email, COALESCE(telefone, '') AS telefone
            """, (nome, email, telefone, cpf))
            resultado = dict(cursor.fetchone())

        registrar_auditoria_nosql(
            entidade_sql="cliente",
            operacao="UPDATE",
            id_registro=cpf,
            ator=_montar_ator_admin(usuario),
            antes=antes,
            depois=resultado,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} atualizou cadastro do cliente '{resultado['nome']}'"
        )

        return jsonify({
            "mensagem": "Cliente atualizado com sucesso!",
            "cliente": {
                "cpf": resultado["cpf_cliente"],
                "nome": resultado["nome"],
                "email": resultado["email"],
                "telefone": resultado["telefone"] or ""
            }
        }), 200

    except UniqueViolation:
        return jsonify({"erro": "Este e-mail já está cadastrado."}), 409
    except Exception:
        app.logger.exception("Erro ao editar cliente administrativo")
        return jsonify({"erro": "Não foi possível atualizar o cliente."}), 500


# ========================================
# PAINEL — INDICADORES REAIS (ADM E GERENTE | ROLE 'consulta')
# ========================================

@app.route("/api/admin/painel", methods=["GET"])
def consultar_painel_admin():
    _, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE"))
    if erro:
        return erro

    try:
        with get_admin_db_cursor(commit=False, modo_apenas_leitura=True) as cursor:
            cursor.execute("""
                SELECT
                    COUNT(id_produto) AS total,
                    COUNT(id_produto) FILTER (WHERE ativo IS TRUE) AS ativos
                FROM public.produto
            """)
            indicadores_produtos = cursor.fetchone()

            cursor.execute("""
                SELECT
                    COUNT(id_pedido) AS total,
                    COUNT(id_pedido) FILTER (WHERE UPPER(status::text) = 'PENDENTE') AS pendentes,
                    COUNT(id_pedido) FILTER (WHERE UPPER(status::text) = 'PAGO') AS pagos,
                    COUNT(id_pedido) FILTER (WHERE UPPER(status::text) = 'CONCLUIDO') AS concluidos,
                    COUNT(id_pedido) FILTER (WHERE UPPER(status::text) = 'CANCELADO') AS cancelados,
                    COALESCE(SUM(
                        CASE
                            WHEN UPPER(status::text) IN ('PAGO', 'CONCLUIDO')
                            THEN total
                            ELSE 0
                        END
                    ), 0) AS valor_marcado_pago
                FROM public.pedido
            """)
            indicadores_pedidos = cursor.fetchone()

            cursor.execute("SELECT COUNT(cpf_cliente) AS total FROM public.cliente")
            indicadores_clientes = cursor.fetchone()

            cursor.execute("""
                SELECT
                    p.id_pedido,
                    p.data_pedido,
                    p.status,
                    p.total,
                    c.nome AS cliente
                FROM public.pedido p
                LEFT JOIN public.cliente c
                    ON c.cpf_cliente = p.cpf_cliente
                ORDER BY
                    p.data_pedido DESC NULLS LAST,
                    p.id_pedido DESC
                LIMIT 8
            """)
            registros_pedidos = cursor.fetchall()

            ids_pedidos = [pedido["id_pedido"] for pedido in registros_pedidos]
            itens_por_pedido = {id_pedido: [] for id_pedido in ids_pedidos}

            if ids_pedidos:
                cursor.execute("""
                    SELECT ip.id_pedido, pr.nome AS produto, ip.quantidade
                    FROM public.item_pedido ip
                    JOIN public.produto pr
                        ON pr.id_produto = ip.id_produto
                    WHERE ip.id_pedido = ANY(%s)
                    ORDER BY ip.id_pedido, ip.id_produto
                """, (ids_pedidos,))
                for item in cursor.fetchall():
                    itens_por_pedido[item["id_pedido"]].append({
                        "nome": item["produto"],
                        "quantidade": item["quantidade"]
                    })

        recentes = [
            {
                "id": pedido["id_pedido"],
                "cliente": pedido["cliente"] or "Cliente não identificado",
                "data": pedido["data_pedido"].isoformat() if pedido["data_pedido"] else None,
                "total": str(pedido["total"] or 0),
                "status": str(pedido["status"]),
                "produtos": itens_por_pedido[pedido["id_pedido"]]
            }
            for pedido in registros_pedidos
        ]

        return jsonify({
            "resumo": {
                "produtos": {
                    "total": indicadores_produtos["total"],
                    "ativos": indicadores_produtos["ativos"]
                },
                "pedidos": {
                    "total": indicadores_pedidos["total"],
                    "pendentes": indicadores_pedidos["pendentes"],
                    "pagos": indicadores_pedidos["pagos"],
                    "concluidos": indicadores_pedidos["concluidos"],
                    "cancelados": indicadores_pedidos["cancelados"]
                },
                "clientes": indicadores_clientes["total"],
                "valor_marcado_pago": str(indicadores_pedidos["valor_marcado_pago"])
            },
            "pedidos_recentes": recentes
        }), 200

    except Exception:
        app.logger.exception("Erro ao consultar o painel administrativo")
        return jsonify({"erro": "Não foi possível carregar os indicadores do painel."}), 500


# ========================================
# CATEGORIAS (ADM, GERENTE, FUNCIONÁRIO)
# ========================================

def validar_dados_categoria(dados):
    if not isinstance(dados, dict):
        return None, None, "Dados inválidos."

    nome = dados.get("nome")
    descricao = dados.get("descricao", "")
    if not isinstance(nome, str) or not isinstance(descricao, str):
        return None, None, "Nome e descrição devem ser textos."

    nome, descricao = nome.strip(), descricao.strip()
    if not nome or len(nome) > 80:
        return None, None, "Informe um nome de até 80 caracteres."
    if len(descricao) > 250:
        return None, None, "A descrição deve ter no máximo 250 caracteres."

    return nome, descricao, None


@app.route("/api/admin/categorias", methods=["GET"])
def listar_categorias_admin():
    _, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    try:
        with get_admin_db_cursor() as cursor:
            cursor.execute("""
                SELECT
                    c.id_categoria,
                    c.nome,
                    c.descricao,
                    COUNT(p.id_produto)::integer AS produtos_vinculados
                FROM public.categoria c
                LEFT JOIN public.produto p
                  ON p.id_categoria = c.id_categoria
                GROUP BY c.id_categoria, c.nome, c.descricao
                ORDER BY c.id_categoria
            """)
            registros = cursor.fetchall()

        return jsonify({"categorias": [
            {
                "id": registro["id_categoria"],
                "nome": registro["nome"],
                "descricao": registro["descricao"] or "",
                "produtos_vinculados": registro["produtos_vinculados"]
            }
            for registro in registros
        ]}), 200

    except Exception:
        app.logger.exception("Erro ao consultar categorias")
        return jsonify({"erro": "Não foi possível consultar as categorias."}), 500


@app.route("/api/admin/categorias", methods=["POST"])
def cadastrar_categoria_admin():
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    nome, descricao, erro_val = validar_dados_categoria(request.get_json(silent=True))
    if erro_val:
        return jsonify({"erro": erro_val}), 400

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT EXISTS (
                    SELECT 1 FROM public.categoria
                    WHERE LOWER(TRIM(nome)) = LOWER(%s)
                ) AS duplicada
            """, (nome,))
            if cursor.fetchone()["duplicada"]:
                return jsonify({"erro": "Já existe uma categoria com esse nome."}), 409

            cursor.execute("""
                INSERT INTO public.categoria (nome, descricao)
                VALUES (%s, %s)
                RETURNING id_categoria, nome, COALESCE(descricao, '') AS descricao
            """, (nome, descricao))
            criada = dict(cursor.fetchone())

        registrar_auditoria_nosql(
            entidade_sql="categoria",
            operacao="INSERT",
            id_registro=criada["id_categoria"],
            ator=_montar_ator_admin(usuario),
            depois=criada,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} cadastrou a categoria '{nome}'"
        )

        return jsonify({
            "mensagem": "Categoria cadastrada com sucesso!",
            "id_categoria": criada["id_categoria"]
        }), 201

    except UniqueViolation:
        return jsonify({"erro": "Já existe uma categoria com esse nome."}), 409
    except Exception:
        app.logger.exception("Erro ao cadastrar categoria")
        return jsonify({"erro": "Não foi possível cadastrar a categoria."}), 500


@app.route("/api/admin/categorias/<int:id_categoria>", methods=["PUT"])
def editar_categoria_admin(id_categoria):
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    nome, descricao, erro_val = validar_dados_categoria(request.get_json(silent=True))
    if erro_val:
        return jsonify({"erro": erro_val}), 400

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute(
                "SELECT id_categoria, nome, COALESCE(descricao, '') AS descricao FROM public.categoria WHERE id_categoria = %s",
                (id_categoria,)
            )
            anterior = cursor.fetchone()
            if not anterior:
                return jsonify({"erro": "Categoria não encontrada."}), 404
            antes = dict(anterior)

            cursor.execute("""
                SELECT EXISTS (
                    SELECT 1 FROM public.categoria
                    WHERE LOWER(TRIM(nome)) = LOWER(%s)
                      AND id_categoria <> %s
                ) AS duplicada
            """, (nome, id_categoria))
            if cursor.fetchone()["duplicada"]:
                return jsonify({"erro": "Já existe outra categoria com esse nome."}), 409

            cursor.execute("""
                UPDATE public.categoria
                SET nome = %s, descricao = %s
                WHERE id_categoria = %s
                RETURNING id_categoria, nome, COALESCE(descricao, '') AS descricao
            """, (nome, descricao, id_categoria))
            depois = dict(cursor.fetchone())

        registrar_auditoria_nosql(
            entidade_sql="categoria",
            operacao="UPDATE",
            id_registro=id_categoria,
            ator=_montar_ator_admin(usuario),
            antes=antes,
            depois=depois,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} atualizou a categoria #{id_categoria} ('{nome}')"
        )

        return jsonify({"mensagem": "Categoria atualizada com sucesso!"}), 200

    except UniqueViolation:
        return jsonify({"erro": "Já existe outra categoria com esse nome."}), 409
    except Exception:
        app.logger.exception("Erro ao editar categoria")
        return jsonify({"erro": "Não foi possível editar a categoria."}), 500


@app.route("/api/admin/categorias/<int:id_categoria>", methods=["DELETE"])
def excluir_categoria_admin(id_categoria):
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT EXISTS (
                    SELECT 1 FROM public.produto
                    WHERE id_categoria = %s
                ) AS vinculada
            """, (id_categoria,))
            if cursor.fetchone()["vinculada"]:
                return jsonify({
                    "erro": "Não é possível excluir uma categoria que possui produtos vinculados."
                }), 409

            cursor.execute("""
                DELETE FROM public.categoria
                WHERE id_categoria = %s
                RETURNING id_categoria, nome, COALESCE(descricao, '') AS descricao
            """, (id_categoria,))
            registro = cursor.fetchone()

        if not registro:
            return jsonify({"erro": "Categoria não encontrada."}), 404

        antes = dict(registro)
        registrar_auditoria_nosql(
            entidade_sql="categoria",
            operacao="DELETE",
            id_registro=id_categoria,
            ator=_montar_ator_admin(usuario),
            antes=antes,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} excluiu a categoria #{id_categoria} ('{antes['nome']}')"
        )

        return jsonify({"mensagem": "Categoria excluída com sucesso!"}), 200

    except ForeignKeyViolation:
        return jsonify({
            "erro": "A categoria está sendo utilizada por outros registros e não pode ser excluída."
        }), 409
    except Exception:
        app.logger.exception("Erro ao excluir categoria")
        return jsonify({"erro": "Não foi possível excluir a categoria."}), 500


# ========================================
# FORNECEDORES (LEITURA: ADM/GERENTE + SELECT PRODUTOS | ESCRITA: SOMENTE ADM)
# ========================================

def validar_dados_fornecedor(dados):
    if not isinstance(dados, dict):
        return None, "Dados inválidos."

    campos = ("nome", "cnpj", "email", "telefone")
    if any(not isinstance(dados.get(campo, ""), str) for campo in campos):
        return None, "Informe os dados do fornecedor como texto."

    resultado = {chave: dados.get(chave, "").strip() for chave in campos}
    nome, cnpj = resultado["nome"], resultado["cnpj"]
    email, telefone = resultado["email"], resultado["telefone"]

    if not nome or len(nome) > 120:
        return None, "Informe o nome do fornecedor (máximo 120 caracteres)."
    if not email or len(email) > 150 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return None, "Informe um e-mail válido (máximo 150 caracteres)."
    if len(telefone) > 20:
        return None, "Telefone muito longo (máximo 20 caracteres)."
    if cnpj:
        digitos = re.sub(r"\D", "", cnpj)
        if len(cnpj) > 18 or len(digitos) != 14 or not re.fullmatch(r"[\d./ -]+", cnpj):
            return None, "Informe um CNPJ com 14 dígitos."
        resultado["cnpj_digitos"] = digitos
    else:
        resultado["cnpj_digitos"] = ""

    return resultado, None


def fornecedor_duplicado(cursor, fornecedor, id_atual=None):
    cursor.execute("""
        SELECT id_fornecedor
        FROM public.fornecedor
        WHERE (
            LOWER(TRIM(nome)) = LOWER(%s)
            OR (
                %s <> ''
                AND regexp_replace(COALESCE(cnpj, ''), '[^0-9]', '', 'g') = %s
            )
        )
        AND (%s IS NULL OR id_fornecedor <> %s)
        LIMIT 1
    """, (
        fornecedor["nome"], fornecedor["cnpj_digitos"],
        fornecedor["cnpj_digitos"], id_atual, id_atual
    ))
    return cursor.fetchone() is not None


@app.route("/api/admin/fornecedores", methods=["GET"])
def listar_fornecedores_admin():
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE", "FUNCIONARIO"))
    if erro:
        return erro

    cargo = str(usuario["cargo"]).upper()
    pode_gerenciar = (cargo == "ADMINISTRADOR")

    try:
        with get_admin_db_cursor() as cursor:
            cursor.execute("""
                SELECT f.id_fornecedor, f.nome, f.cnpj, f.email, f.telefone,
                       COUNT(p.id_produto)::integer AS produtos_vinculados
                FROM public.fornecedor f
                LEFT JOIN public.produto p ON p.id_fornecedor = f.id_fornecedor
                GROUP BY f.id_fornecedor, f.nome, f.cnpj, f.email, f.telefone
                ORDER BY f.id_fornecedor
            """)
            registros = cursor.fetchall()

        if cargo == "FUNCIONARIO":
            fornecedores = [
                {"id": r["id_fornecedor"], "nome": r["nome"]}
                for r in registros
            ]
        else:
            fornecedores = [
                {
                    "id": r["id_fornecedor"],
                    "nome": r["nome"],
                    "cnpj": r["cnpj"] or "",
                    "email": r["email"] or "",
                    "telefone": r["telefone"] or "",
                    "produtos_vinculados": r["produtos_vinculados"]
                }
                for r in registros
            ]

        return jsonify({
            "pode_gerenciar": pode_gerenciar,
            "cargo_label": ROTULOS_CARGO.get(cargo, cargo),
            "fornecedores": fornecedores
        }), 200
    except Exception:
        app.logger.exception("Erro ao consultar fornecedores")
        return jsonify({"erro": "Não foi possível consultar os fornecedores."}), 500


@app.route("/api/admin/fornecedores", methods=["POST"])
def cadastrar_fornecedor_admin():
    usuario, erro = exigir_acesso(("ADMINISTRADOR",))
    if erro:
        return erro

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            fornecedor, erro_val = validar_dados_fornecedor(request.get_json(silent=True))
            if erro_val:
                return jsonify({"erro": erro_val}), 400
            if fornecedor_duplicado(cursor, fornecedor):
                return jsonify({"erro": "Já existe fornecedor com esse nome ou CNPJ."}), 409

            cursor.execute("""
                INSERT INTO public.fornecedor (nome, cnpj, telefone, email)
                VALUES (%s, %s, %s, %s)
                RETURNING id_fornecedor, nome, COALESCE(cnpj, '') AS cnpj, COALESCE(telefone, '') AS telefone, email
            """, (
                fornecedor["nome"], fornecedor["cnpj"] or None,
                fornecedor["telefone"] or None, fornecedor["email"]
            ))
            criado = dict(cursor.fetchone())

        registrar_auditoria_nosql(
            entidade_sql="fornecedor",
            operacao="INSERT",
            id_registro=criado["id_fornecedor"],
            ator=_montar_ator_admin(usuario),
            depois=criado,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} cadastrou o fornecedor '{criado['nome']}'"
        )

        return jsonify({
            "mensagem": "Fornecedor cadastrado com sucesso!",
            "id_fornecedor": criado["id_fornecedor"]
        }), 201
    except UniqueViolation:
        return jsonify({"erro": "Nome, CNPJ ou e-mail já cadastrado."}), 409
    except Exception:
        app.logger.exception("Erro ao cadastrar fornecedor")
        return jsonify({"erro": "Não foi possível cadastrar o fornecedor."}), 500


@app.route("/api/admin/fornecedores/<int:id_fornecedor>", methods=["PUT"])
def editar_fornecedor_admin(id_fornecedor):
    usuario, erro = exigir_acesso(("ADMINISTRADOR",))
    if erro:
        return erro

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT id_fornecedor, nome, COALESCE(cnpj, '') AS cnpj, COALESCE(telefone, '') AS telefone, COALESCE(email, '') AS email
                FROM public.fornecedor
                WHERE id_fornecedor = %s
            """, (id_fornecedor,))
            anterior = cursor.fetchone()
            if not anterior:
                return jsonify({"erro": "Fornecedor não encontrado."}), 404
            antes = dict(anterior)

            fornecedor, erro_val = validar_dados_fornecedor(request.get_json(silent=True))
            if erro_val:
                return jsonify({"erro": erro_val}), 400
            if fornecedor_duplicado(cursor, fornecedor, id_fornecedor):
                return jsonify({"erro": "Já existe outro fornecedor com esse nome ou CNPJ."}), 409

            cursor.execute("""
                UPDATE public.fornecedor
                SET nome = %s, cnpj = %s, telefone = %s, email = %s
                WHERE id_fornecedor = %s
                RETURNING id_fornecedor, nome, COALESCE(cnpj, '') AS cnpj, COALESCE(telefone, '') AS telefone, COALESCE(email, '') AS email
            """, (
                fornecedor["nome"], fornecedor["cnpj"] or None,
                fornecedor["telefone"] or None, fornecedor["email"], id_fornecedor
            ))
            depois = dict(cursor.fetchone())

        registrar_auditoria_nosql(
            entidade_sql="fornecedor",
            operacao="UPDATE",
            id_registro=id_fornecedor,
            ator=_montar_ator_admin(usuario),
            antes=antes,
            depois=depois,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} atualizou o fornecedor #{id_fornecedor} ('{depois['nome']}')"
        )

        return jsonify({"mensagem": "Fornecedor atualizado com sucesso!"}), 200
    except UniqueViolation:
        return jsonify({"erro": "Nome, CNPJ ou e-mail já cadastrado."}), 409
    except Exception:
        app.logger.exception("Erro ao editar fornecedor")
        return jsonify({"erro": "Não foi possível editar o fornecedor."}), 500


@app.route("/api/admin/fornecedores/<int:id_fornecedor>", methods=["DELETE"])
def excluir_fornecedor_admin(id_fornecedor):
    usuario, erro = exigir_acesso(("ADMINISTRADOR",))
    if erro:
        return erro

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT EXISTS (
                    SELECT 1 FROM public.produto WHERE id_fornecedor = %s
                ) AS vinculado
            """, (id_fornecedor,))
            if cursor.fetchone()["vinculado"]:
                return jsonify({
                    "erro": "Esse fornecedor possui produtos vinculados e não pode ser excluído."
                }), 409

            cursor.execute("""
                DELETE FROM public.fornecedor
                WHERE id_fornecedor = %s
                RETURNING id_fornecedor, nome, COALESCE(cnpj, '') AS cnpj, COALESCE(telefone, '') AS telefone, COALESCE(email, '') AS email
            """, (id_fornecedor,))
            registro = cursor.fetchone()

        if not registro:
            return jsonify({"erro": "Fornecedor não encontrado."}), 404

        antes = dict(registro)
        registrar_auditoria_nosql(
            entidade_sql="fornecedor",
            operacao="DELETE",
            id_registro=id_fornecedor,
            ator=_montar_ator_admin(usuario),
            antes=antes,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} excluiu o fornecedor #{id_fornecedor} ('{antes['nome']}')"
        )

        return jsonify({"mensagem": "Fornecedor excluído com sucesso!"}), 200
    except ForeignKeyViolation:
        return jsonify({
            "erro": "O fornecedor está vinculado a outros registros e não pode ser excluído."
        }), 409
    except Exception:
        app.logger.exception("Erro ao excluir fornecedor")
        return jsonify({"erro": "Não foi possível excluir o fornecedor."}), 500


# ========================================
# ESTOQUE DIGITAL (SOMENTE ADM E GERENTE)
# ========================================

@app.route("/api/admin/estoque", methods=["GET"])
def consultar_estoque_admin():
    _, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE"))
    if erro:
        return erro

    try:
        with get_admin_db_cursor() as cursor:
            cursor.execute("""
                SELECT p.id_produto, p.nome, p.ativo,
                       COALESCE(e.quantidade, 0)::integer AS quantidade,
                       COALESCE(e.minimo, 5)::integer AS minimo,
                       (e.id_produto IS NOT NULL) AS configurado
                  FROM public.produto AS p
                  LEFT JOIN public.estoque AS e
                    ON e.id_produto = p.id_produto
                 ORDER BY p.id_produto
            """)
            registros = cursor.fetchall()

        estoque = [
            {
                "id": linha["id_produto"],
                "nome": linha["nome"],
                "ativo": linha["ativo"],
                "quantidade": linha["quantidade"],
                "minimo": linha["minimo"],
                "configurado": linha["configurado"]
            }
            for linha in registros
        ]
        return jsonify({"estoque": estoque}), 200
    except Exception:
        app.logger.exception("Erro ao consultar estoque de licenças")
        return jsonify({"erro": "Não foi possível consultar o estoque."}), 500


@app.route("/api/admin/estoque/<int:id_produto>", methods=["PUT"])
def atualizar_estoque_admin(id_produto):
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE"))
    if erro:
        return erro

    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"erro": "Envie os dados do estoque em JSON."}), 400

    quantidade = dados.get("quantidade")
    minimo = dados.get("minimo")
    if (
        type(quantidade) is not int
        or type(minimo) is not int
        or quantidade < 0
        or minimo < 0
        or quantidade > 1000000
        or minimo > 1000000
    ):
        return jsonify({
            "erro": "Quantidade e estoque mínimo devem ser inteiros entre 0 e 1.000.000."
        }), 400

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute(
                "SELECT id_produto, nome FROM public.produto WHERE id_produto = %s",
                (id_produto,)
            )
            prod = cursor.fetchone()
            if prod is None:
                return jsonify({"erro": "Produto não encontrado."}), 404

            cursor.execute(
                "SELECT id_produto, quantidade, minimo FROM public.estoque WHERE id_produto = %s",
                (id_produto,)
            )
            anterior = cursor.fetchone()
            antes = dict(anterior) if anterior else {"id_produto": id_produto, "quantidade": 0, "minimo": 5}

            cursor.execute("""
                INSERT INTO public.estoque (id_produto, quantidade, minimo)
                VALUES (%s, %s, %s)
                ON CONFLICT (id_produto)
                DO UPDATE SET
                    quantidade = EXCLUDED.quantidade,
                    minimo = EXCLUDED.minimo
                RETURNING id_produto, quantidade, minimo
            """, (id_produto, quantidade, minimo))
            registro = dict(cursor.fetchone())

        delta_qtd = registro["quantidade"] - antes["quantidade"]
        registrar_auditoria_nosql(
            entidade_sql="estoque",
            operacao="UPDATE" if anterior else "INSERT",
            id_registro=id_produto,
            ator=_montar_ator_admin(usuario),
            antes=antes,
            depois=registro,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} ajustou estoque de '{prod['nome']}' para {quantidade} un. (delta: {delta_qtd:+d})",
            metadados={
                "nome_produto": prod["nome"],
                "delta_quantidade": delta_qtd,
                "motivo": "AJUSTE_MANUAL_ADMIN"
            }
        )

        return jsonify({
            "mensagem": "Estoque atualizado com sucesso!",
            "produto": registro
        }), 200
    except Exception:
        app.logger.exception("Erro ao atualizar estoque de licenças")
        return jsonify({"erro": "Não foi possível atualizar o estoque."}), 500


# ========================================
# FUNCIONÁRIOS — CRUD REAL EM public.acesso_admin (ADM vs. GERENTE)
# ========================================

def validar_dados_funcionario(dados, exigir_senha=True):
    if not isinstance(dados, dict):
        return None, "Dados inválidos."

    nome = str(dados.get("nome") or "").strip()
    login_usuario = str(dados.get("login_usuario") or "").strip().lower()
    email = str(dados.get("email") or "").strip().lower()
    telefone = re.sub(r"\D", "", str(dados.get("telefone") or ""))
    cargo = str(dados.get("cargo") or "").strip().upper()
    senha = str(dados.get("senha") or "")
    ativo_raw = dados.get("ativo", True)

    if isinstance(ativo_raw, str):
        ativo = ativo_raw.strip().lower() in ("true", "1", "ativo")
    elif isinstance(ativo_raw, bool):
        ativo = ativo_raw
    else:
        return None, "Status inválido."

    if not nome or len(nome) > 120:
        return None, "Informe o nome completo (máximo 120 caracteres)."

    if not email or len(email) > 150 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return None, "Informe um e-mail válido."

    if not login_usuario:
        login_usuario = re.sub(r"[^a-z0-9._-]", "", email.split("@")[0])[:40]

    if not login_usuario or len(login_usuario) < 3 or len(login_usuario) > 50 or not re.fullmatch(r"[a-z0-9._-]+", login_usuario):
        return None, "O login de usuário deve ter entre 3 e 50 caracteres (letras, números, ponto, traço ou sublinhado)."

    if telefone and not (10 <= len(telefone) <= 13):
        return None, "Telefone deve ter entre 10 e 13 dígitos."

    if cargo not in CARGOS_VALIDOS:
        return None, "Selecione um cargo válido."

    if exigir_senha and len(senha) < 6:
        return None, "A senha inicial deve ter pelo menos 6 caracteres."

    if not exigir_senha and senha and len(senha) < 6:
        return None, "A nova senha deve ter pelo menos 6 caracteres."

    return {
        "nome": nome,
        "login_usuario": login_usuario,
        "email": email,
        "telefone": telefone or None,
        "cargo": cargo,
        "senha": senha,
        "ativo": ativo
    }, None


@app.route("/api/admin/funcionarios", methods=["GET"])
def listar_funcionarios_admin():
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE"))
    if erro:
        return erro

    cargo_logado = str(usuario["cargo"]).upper()
    cargos_gerenciaveis = PERFIL_ACESSO_POR_CARGO[cargo_logado]["permissoes"]["cargos_gerenciaveis"]

    try:
        with get_admin_db_cursor() as cursor:
            cursor.execute("""
                SELECT
                    id_admin,
                    nome,
                    login_usuario,
                    email,
                    COALESCE(telefone, '') AS telefone,
                    COALESCE(
                        UPPER(cargo),
                        CASE WHEN acesso_total_site IS TRUE THEN 'ADMINISTRADOR' ELSE 'FUNCIONARIO' END
                    ) AS cargo,
                    ativo,
                    ultimo_acesso,
                    criado_em
                FROM public.acesso_admin
                ORDER BY
                    CASE COALESCE(UPPER(cargo), 'FUNCIONARIO')
                        WHEN 'ADMINISTRADOR' THEN 1
                        WHEN 'GERENTE' THEN 2
                        WHEN 'FUNCIONARIO' THEN 3
                        WHEN 'ATENDENTE' THEN 4
                        ELSE 5
                    END,
                    id_admin ASC
            """)
            registros = cursor.fetchall()

        funcionarios = []
        for r in registros:
            cargo_item = str(r["cargo"]).upper()
            eh_proprio = (r["id_admin"] == usuario["id_admin"])
            pode_gerenciar_item = (cargo_item in cargos_gerenciaveis)
            funcionarios.append({
                "id": r["id_admin"],
                "nome": r["nome"],
                "login_usuario": r["login_usuario"],
                "email": r["email"],
                "telefone": r["telefone"] or "",
                "cargo": cargo_item,
                "cargo_label": ROTULOS_CARGO.get(cargo_item, cargo_item),
                "ativo": bool(r["ativo"]),
                "ultimo_acesso": r["ultimo_acesso"].isoformat() if r["ultimo_acesso"] else None,
                "criado_em": r["criado_em"].isoformat() if r["criado_em"] else None,
                "eh_proprio": eh_proprio,
                "pode_editar": pode_gerenciar_item,
                "pode_excluir": pode_gerenciar_item and not eh_proprio
            })

        return jsonify({
            "usuario_atual_id": usuario["id_admin"],
            "cargo_atual": cargo_logado,
            "cargo_atual_label": ROTULOS_CARGO.get(cargo_logado, cargo_logado),
            "cargos_gerenciaveis": [
                {"valor": c, "label": ROTULOS_CARGO[c]}
                for c in cargos_gerenciaveis
            ],
            "funcionarios": funcionarios
        }), 200

    except Exception:
        app.logger.exception("Erro ao listar funcionários")
        return jsonify({"erro": "Não foi possível carregar os funcionários."}), 500


@app.route("/api/admin/funcionarios", methods=["POST"])
def cadastrar_funcionario_admin():
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE"))
    if erro:
        return erro

    cargo_logado = str(usuario["cargo"]).upper()
    cargos_gerenciaveis = PERFIL_ACESSO_POR_CARGO[cargo_logado]["permissoes"]["cargos_gerenciaveis"]

    dados_val, erro_val = validar_dados_funcionario(request.get_json(silent=True), exigir_senha=True)
    if erro_val:
        return jsonify({"erro": erro_val}), 400

    if dados_val["cargo"] not in cargos_gerenciaveis:
        return jsonify({
            "erro": f"Seu cargo ({ROTULOS_CARGO[cargo_logado]}) não tem permissão para cadastrar {ROTULOS_CARGO[dados_val['cargo']]}."
        }), 403

    acesso_total = (dados_val["cargo"] == "ADMINISTRADOR")

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT id_admin
                FROM public.acesso_admin
                WHERE LOWER(email) = LOWER(%s)
                   OR LOWER(login_usuario) = LOWER(%s)
                LIMIT 1
            """, (dados_val["email"], dados_val["login_usuario"]))
            if cursor.fetchone():
                return jsonify({"erro": "Já existe um colaborador com este e-mail ou login de usuário."}), 409

            cursor.execute("""
                INSERT INTO public.acesso_admin (
                    nome,
                    login_usuario,
                    email,
                    telefone,
                    senha_hash,
                    role_banco,
                    cargo,
                    acesso_total_site,
                    acesso_total_db,
                    ativo
                )
                VALUES (
                    %s, %s, %s, %s,
                    extensions.crypt(%s, extensions.gen_salt('bf')),
                    'administrador',
                    %s, %s, %s, %s
                )
                RETURNING id_admin, nome, login_usuario, email, COALESCE(telefone, '') AS telefone, cargo, acesso_total_site, ativo
            """, (
                dados_val["nome"],
                dados_val["login_usuario"],
                dados_val["email"],
                dados_val["telefone"],
                dados_val["senha"],
                dados_val["cargo"],
                acesso_total,
                acesso_total,
                dados_val["ativo"]
            ))
            criado = dict(cursor.fetchone())

        registrar_auditoria_nosql(
            entidade_sql="acesso_admin",
            operacao="INSERT",
            id_registro=criado["id_admin"],
            ator=_montar_ator_admin(usuario),
            depois=criado,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} cadastrou colaborador '{criado['nome']}' ({criado['cargo']})"
        )

        return jsonify({
            "mensagem": "Funcionário cadastrado com sucesso!",
            "id_admin": criado["id_admin"]
        }), 201

    except UniqueViolation:
        return jsonify({"erro": "E-mail ou login de usuário já cadastrado."}), 409
    except Exception:
        app.logger.exception("Erro ao cadastrar funcionário")
        return jsonify({"erro": "Não foi possível cadastrar o funcionário."}), 500


@app.route("/api/admin/funcionarios/<int:id_admin>", methods=["PUT"])
def editar_funcionario_admin(id_admin):
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE"))
    if erro:
        return erro

    cargo_logado = str(usuario["cargo"]).upper()
    cargos_gerenciaveis = PERFIL_ACESSO_POR_CARGO[cargo_logado]["permissoes"]["cargos_gerenciaveis"]

    dados_val, erro_val = validar_dados_funcionario(request.get_json(silent=True), exigir_senha=False)
    if erro_val:
        return jsonify({"erro": erro_val}), 400

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT
                    id_admin,
                    nome,
                    login_usuario,
                    email,
                    COALESCE(telefone, '') AS telefone,
                    COALESCE(UPPER(cargo), 'FUNCIONARIO') AS cargo,
                    acesso_total_site,
                    ativo
                FROM public.acesso_admin
                WHERE id_admin = %s
                LIMIT 1
            """, (id_admin,))
            alvo = cursor.fetchone()

            if not alvo:
                return jsonify({"erro": "Funcionário não encontrado."}), 404

            antes = dict(alvo)
            cargo_alvo_atual = str(alvo["cargo"]).upper()

            if cargo_alvo_atual not in cargos_gerenciaveis:
                return jsonify({
                    "erro": f"Seu cargo ({ROTULOS_CARGO[cargo_logado]}) não pode editar um {ROTULOS_CARGO.get(cargo_alvo_atual, cargo_alvo_atual)}."
                }), 403

            if dados_val["cargo"] not in cargos_gerenciaveis:
                return jsonify({
                    "erro": f"Seu cargo ({ROTULOS_CARGO[cargo_logado]}) não pode atribuir o cargo {ROTULOS_CARGO[dados_val['cargo']]}."
                }), 403

            if id_admin == usuario["id_admin"]:
                if not dados_val["ativo"]:
                    return jsonify({"erro": "Você não pode desativar a sua própria conta."}), 409
                if dados_val["cargo"] != cargo_logado:
                    return jsonify({"erro": "Você não pode alterar o seu próprio cargo."}), 409

            cursor.execute("""
                SELECT id_admin
                FROM public.acesso_admin
                WHERE (LOWER(email) = LOWER(%s) OR LOWER(login_usuario) = LOWER(%s))
                  AND id_admin <> %s
                LIMIT 1
            """, (dados_val["email"], dados_val["login_usuario"], id_admin))
            if cursor.fetchone():
                return jsonify({"erro": "Já existe outro colaborador com este e-mail ou login."}), 409

            acesso_total = (dados_val["cargo"] == "ADMINISTRADOR")
            senha_alterada = bool(dados_val["senha"])

            if senha_alterada:
                cursor.execute("""
                    UPDATE public.acesso_admin
                    SET
                        nome = %s,
                        login_usuario = %s,
                        email = %s,
                        telefone = %s,
                        cargo = %s,
                        acesso_total_site = %s,
                        acesso_total_db = %s,
                        ativo = %s,
                        senha_hash = extensions.crypt(%s, extensions.gen_salt('bf'))
                    WHERE id_admin = %s
                    RETURNING id_admin, nome, login_usuario, email, COALESCE(telefone, '') AS telefone, cargo, acesso_total_site, ativo
                """, (
                    dados_val["nome"],
                    dados_val["login_usuario"],
                    dados_val["email"],
                    dados_val["telefone"],
                    dados_val["cargo"],
                    acesso_total,
                    acesso_total,
                    dados_val["ativo"],
                    dados_val["senha"],
                    id_admin
                ))
            else:
                cursor.execute("""
                    UPDATE public.acesso_admin
                    SET
                        nome = %s,
                        login_usuario = %s,
                        email = %s,
                        telefone = %s,
                        cargo = %s,
                        acesso_total_site = %s,
                        acesso_total_db = %s,
                        ativo = %s
                    WHERE id_admin = %s
                    RETURNING id_admin, nome, login_usuario, email, COALESCE(telefone, '') AS telefone, cargo, acesso_total_site, ativo
                """, (
                    dados_val["nome"],
                    dados_val["login_usuario"],
                    dados_val["email"],
                    dados_val["telefone"],
                    dados_val["cargo"],
                    acesso_total,
                    acesso_total,
                    dados_val["ativo"],
                    id_admin
                ))
            depois = dict(cursor.fetchone())

        registrar_auditoria_nosql(
            entidade_sql="acesso_admin",
            operacao="UPDATE",
            id_registro=id_admin,
            ator=_montar_ator_admin(usuario),
            antes=antes,
            depois=depois,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} atualizou colaborador #{id_admin} ('{depois['nome']}')",
            metadados={"senha_alterada": senha_alterada}
        )

        return jsonify({"mensagem": "Funcionário atualizado com sucesso!"}), 200

    except UniqueViolation:
        return jsonify({"erro": "E-mail ou login de usuário já cadastrado."}), 409
    except Exception:
        app.logger.exception("Erro ao editar funcionário")
        return jsonify({"erro": "Não foi possível atualizar o funcionário."}), 500


@app.route("/api/admin/funcionarios/<int:id_admin>", methods=["DELETE"])
def excluir_funcionario_admin(id_admin):
    usuario, erro = exigir_acesso(("ADMINISTRADOR", "GERENTE"))
    if erro:
        return erro

    if id_admin == usuario["id_admin"]:
        return jsonify({"erro": "Você não pode excluir a sua própria conta."}), 409

    cargo_logado = str(usuario["cargo"]).upper()
    cargos_gerenciaveis = PERFIL_ACESSO_POR_CARGO[cargo_logado]["permissoes"]["cargos_gerenciaveis"]

    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT
                    id_admin,
                    nome,
                    login_usuario,
                    email,
                    COALESCE(telefone, '') AS telefone,
                    COALESCE(UPPER(cargo), 'FUNCIONARIO') AS cargo,
                    ativo
                FROM public.acesso_admin
                WHERE id_admin = %s
                LIMIT 1
            """, (id_admin,))
            alvo = cursor.fetchone()

            if not alvo:
                return jsonify({"erro": "Funcionário não encontrado."}), 404

            antes = dict(alvo)
            cargo_alvo = str(alvo["cargo"]).upper()
            if cargo_alvo not in cargos_gerenciaveis:
                return jsonify({
                    "erro": f"Seu cargo ({ROTULOS_CARGO[cargo_logado]}) não pode excluir um {ROTULOS_CARGO.get(cargo_alvo, cargo_alvo)}."
                }), 403

            cursor.execute(
                "DELETE FROM public.acesso_admin WHERE id_admin = %s RETURNING id_admin",
                (id_admin,)
            )

        registrar_auditoria_nosql(
            entidade_sql="acesso_admin",
            operacao="DELETE",
            id_registro=id_admin,
            ator=_montar_ator_admin(usuario),
            antes=antes,
            rota_api=_rota_atual(),
            resumo=f"{usuario['nome_completo']} excluiu colaborador #{id_admin} ('{antes['nome']}' - {cargo_alvo})"
        )

        return jsonify({"mensagem": "Funcionário excluído com sucesso!"}), 200

    except Exception:
        app.logger.exception("Erro ao excluir funcionário")
        return jsonify({"erro": "Não foi possível excluir o funcionário."}), 500


# ETAPA 4.5 — consulta administrativa de Combos Empresariais
COMBO_STATUS_ADMIN = (
    'AGUARDANDO_ANALISE', 'APROVADO', 'RECUSADO', 'AGUARDANDO_PAGAMENTO',
    'PAGO', 'CONCLUIDO', 'CANCELADO'
)
COMBO_CARGOS_CONSULTA = ('ADMINISTRADOR', 'GERENTE', 'FUNCIONARIO')

# A role administrador recebeu SELECT na migração 4.1. Nenhuma escrita nesta etapa.
@app.route('/api/admin/combos', methods=['GET'])
def listar_combos_admin():
    _, erro = exigir_acesso(COMBO_CARGOS_CONSULTA)
    if erro:
        return erro
    busca = request.args.get('busca', '').strip()[:200]
    status = request.args.get('status', '').strip().upper()
    if status and status not in COMBO_STATUS_ADMIN:
        return jsonify({'erro': 'Status de combo inválido.'}), 400
    pagina = request.args.get('pagina', '1')
    try:
        pagina = int(pagina)
        if not 1 <= pagina <= 1000000:
            raise ValueError()
    except ValueError:
        return jsonify({'erro': 'Página inválida.'}), 400
    filtros = []
    parametros = []
    if busca:
        cnpj_busca = re.sub(r'[^A-Za-z0-9]', '', busca).upper()
        filtros.append('''(strpos(lower(c.razao_social), lower(%s)) > 0
            OR (%s <> '' AND strpos(c.cnpj, %s) > 0)
            OR c.id_combo::text = %s)''')
        parametros.extend([busca, cnpj_busca, cnpj_busca, busca.lstrip('#').strip()])
    if status:
        filtros.append('c.status = %s')
        parametros.append(status)
    where = ' WHERE ' + ' AND '.join(filtros) if filtros else ''
    limite = 30
    try:
        with get_admin_db_cursor() as cursor:
            cursor.execute('SELECT status, count(*) AS quantidade FROM public.combo_empresarial GROUP BY status')
            contagens = {r['status']: r['quantidade'] for r in cursor.fetchall()}
            cursor.execute('SELECT count(*) AS quantidade FROM public.combo_empresarial c' + where, tuple(parametros))
            total = cursor.fetchone()['quantidade']
            cursor.execute('''SELECT c.id_combo, c.razao_social, c.cnpj, c.status,
                c.criado_em, c.subtotal, c.percentual_desconto, c.valor_desconto, c.total,
                (SELECT count(*) FROM public.combo_item i WHERE i.id_combo = c.id_combo) AS produtos,
                (SELECT COALESCE(sum(i.quantidade),0) FROM public.combo_item i WHERE i.id_combo = c.id_combo) AS licencas
                FROM public.combo_empresarial c''' + where + '''
                ORDER BY c.criado_em DESC, c.id_combo DESC LIMIT %s OFFSET %s''',
                tuple(parametros + [limite, (pagina - 1) * limite]))
            registros = [dict(r) for r in cursor.fetchall()]
        for r in registros:
            for campo in ('id_combo', 'subtotal', 'percentual_desconto', 'valor_desconto', 'total', 'licencas'):
                r[campo] = str(r[campo])
            r['criado_em'] = r['criado_em'].isoformat()
        return jsonify({'combos': registros, 'contagens': contagens, 'total': total,
                        'pagina': pagina, 'limite': limite}), 200
    except Exception:
        app.logger.exception('Erro ao consultar combos empresariais')
        return jsonify({'erro': 'Não foi possível carregar as solicitações empresariais.'}), 500


@app.route('/api/admin/combos/<int:id_combo>', methods=['GET'])
def detalhar_combo_admin(id_combo):
    _, erro = exigir_acesso(COMBO_CARGOS_CONSULTA)
    if erro:
        return erro
    if not 1 <= id_combo <= 9223372036854775807:
        return jsonify({'erro': 'Protocolo inválido.'}), 400
    try:
        with get_admin_db_cursor() as cursor:
            cursor.execute('''SELECT id_combo, cpf_cliente, cnpj, razao_social, responsavel,
                email_corporativo, telefone, status, subtotal, percentual_desconto, valor_desconto,
                total, analisado_por, analisado_em, observacoes, motivo_recusa, id_pedido, criado_em
                FROM public.combo_empresarial WHERE id_combo = %s''', (id_combo,))
            registro = cursor.fetchone()
            if not registro:
                return jsonify({'erro': 'Combo não encontrado.'}), 404
            combo = dict(registro)
            cursor.execute('''SELECT id_produto, nome_produto, quantidade, preco_unitario, subtotal
                FROM public.combo_item WHERE id_combo = %s ORDER BY id_item_combo''', (id_combo,))
            itens = [dict(r) for r in cursor.fetchall()]
            cursor.execute('SELECT COUNT(*) AS n FROM public.entrega WHERE id_pedido=%s AND unidade_combo IS NOT NULL',(combo['id_pedido'],))
            combo['licencas_geradas']=str(cursor.fetchone()['n'])
        for campo in ('id_combo', 'subtotal', 'percentual_desconto', 'valor_desconto', 'total', 'id_pedido', 'analisado_por'):
            if combo[campo] is not None:
                combo[campo] = str(combo[campo])
        for campo in ('criado_em', 'analisado_em'):
            if combo[campo] is not None:
                combo[campo] = combo[campo].isoformat()
        for item in itens:
            for campo in ('id_produto', 'quantidade', 'preco_unitario', 'subtotal'):
                item[campo] = str(item[campo])
        combo['itens'] = itens
        return jsonify({'combo': combo}), 200
    except Exception:
        app.logger.exception('Erro ao detalhar combo empresarial')
        return jsonify({'erro': 'Não foi possível consultar os detalhes do combo.'}), 500


# ETAPA 4.6 — análise empresarial, sem cobrança ou baixa de estoque.
COMBO_CARGOS_ANALISE = ('ADMINISTRADOR', 'GERENTE')


def validar_analise_combo(dados):
    if not isinstance(dados, dict):
        raise ValueError('Informe os dados da análise.')
    acao = dados.get('acao')
    if acao not in ('APROVAR', 'RECUSAR'):
        raise ValueError('Ação inválida.')
    def texto(campo):
        valor = dados.get(campo, '')
        if not isinstance(valor, str) or len(valor.strip()) > 2000 or '\x00' in valor:
            raise ValueError('Observações e motivo devem ter até 2.000 caracteres.')
        return valor.strip()
    obs = texto('observacoes')
    motivo = texto('motivo_recusa')
    if acao == 'RECUSAR':
        if not motivo:
            raise ValueError('Informe o motivo da recusa.')
        return acao, Decimal('0.00'), obs, motivo
    percentual = dados.get('percentual_desconto', '0')
    if not isinstance(percentual, str) or not re.fullmatch(r'[0-9]{1,2}(?:\.[0-9]{1,2})?', percentual):
        raise ValueError('Informe um percentual de 0 a 99,99, com até duas casas decimais.')
    percentual = Decimal(percentual)
    if not Decimal('0') <= percentual < Decimal('100'):
        raise ValueError('O desconto deve ser inferior a 100%.')
    return acao, percentual, obs, None


@app.route('/api/admin/combos/<int:id_combo>/analise', methods=['PATCH'])
def analisar_combo_admin(id_combo):
    usuario, erro = exigir_acesso(COMBO_CARGOS_ANALISE)
    if erro:
        return erro
    if not 1 <= id_combo <= 9223372036854775807:
        return jsonify({'erro': 'Protocolo inválido.'}), 400
    try:
        acao, percentual, obs, motivo = validar_analise_combo(request.get_json(silent=True))
    except ValueError as erro:
        return jsonify({'erro': str(erro)}), 400
    try:
        from decimal import ROUND_HALF_UP
        with get_admin_db_cursor(commit=True) as cursor:
            # Serializa análises simultâneas do mesmo protocolo.
            cursor.execute('''SELECT id_combo, status, subtotal, percentual_desconto,
                valor_desconto, total, analisado_por, analisado_em, observacoes, motivo_recusa
                FROM public.combo_empresarial WHERE id_combo = %s FOR UPDATE''', (id_combo,))
            registro = cursor.fetchone()
            if not registro:
                return jsonify({'erro': 'Combo não encontrado.'}), 404
            antes = dict(registro)
            if antes['status'] != 'AGUARDANDO_ANALISE':
                return jsonify({'erro': 'Esta solicitação já foi analisada. Atualize os detalhes.'}), 409
            if acao == 'APROVAR':
                cursor.execute('''SELECT id_produto, nome_produto, quantidade, subtotal
                    FROM public.combo_item WHERE id_combo = %s ORDER BY id_produto''', (id_combo,))
                itens = list(cursor.fetchall())
                if not itens or sum((i['subtotal'] for i in itens), Decimal('0')) != antes['subtotal']:
                    return jsonify({'erro': 'Itens ou subtotal inconsistentes. Não foi possível aprovar.'}), 409
                ids = [i['id_produto'] for i in itens]
                cursor.execute('''SELECT id_produto, ativo FROM public.produto
                    WHERE id_produto = ANY(%s) ORDER BY id_produto FOR SHARE''', (ids,))
                ativos = {r['id_produto']: r['ativo'] for r in cursor.fetchall()}
                cursor.execute('''SELECT id_produto, quantidade FROM public.estoque
                    WHERE id_produto = ANY(%s) ORDER BY id_produto FOR UPDATE''', (ids,))
                estoque = {r['id_produto']: int(r['quantidade']) for r in cursor.fetchall()}
                faltas = []
                for item in itens:
                    pid = item['id_produto']
                    saldo = estoque.get(pid, 0)
                    if not ativos.get(pid) or saldo < item['quantidade']:
                        faltas.append({'id_produto': str(pid), 'nome': item['nome_produto'],
                            'solicitado': str(item['quantidade']), 'disponivel': str(saldo),
                            'ativo': bool(ativos.get(pid))})
                if faltas:
                    return jsonify({'erro': 'Existem produtos inativos ou com estoque insuficiente. Ajuste o estoque antes de aprovar.', 'faltas': faltas}), 409
                desconto = (antes['subtotal'] * percentual / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                if antes['subtotal'] - desconto <= 0:
                    return jsonify({'erro': 'O valor final deve ser maior que zero.'}), 400
            status = 'APROVADO' if acao == 'APROVAR' else 'RECUSADO'
            cursor.execute('''UPDATE public.combo_empresarial SET status = %s,
                percentual_desconto = %s, analisado_por = %s, analisado_em = now(),
                observacoes = %s, motivo_recusa = %s
                WHERE id_combo = %s AND status = 'AGUARDANDO_ANALISE'
                RETURNING id_combo, status, subtotal, percentual_desconto, valor_desconto,
                    total, analisado_por, analisado_em, observacoes, motivo_recusa''',
                (status, percentual, usuario['id_admin'], obs or None, motivo, id_combo))
            depois = dict(cursor.fetchone())
        # Auditoria pós-COMMIT, conforme o padrão existente. Não desfaz a análise se o Mongo falhar.
        try:
            auditado = registrar_auditoria_nosql(entidade_sql='combo_empresarial', operacao='UPDATE',
                id_registro=id_combo, ator=_montar_ator_admin(usuario), antes=antes, depois=depois,
                rota_api=_rota_atual(), resumo=f'Combo #{id_combo} {status.lower()} pela equipe.',
                metadados={'acao': acao, 'percentual_desconto': str(percentual), 'estoque_reservado': False})
            if not auditado:
                app.logger.warning('Auditoria NoSQL pendente para combo %s', id_combo)
        except Exception:
            auditado = False
            app.logger.exception('Falha na auditoria pós-COMMIT do combo %s', id_combo)
        for campo in ('id_combo', 'subtotal', 'percentual_desconto', 'valor_desconto', 'total', 'analisado_por'):
            depois[campo] = str(depois[campo])
        depois['analisado_em'] = depois['analisado_em'].isoformat()
        return jsonify({'mensagem': 'Combo aprovado com sucesso!' if acao == 'APROVAR' else 'Combo recusado com sucesso.',
            'combo': depois, 'auditoria_registrada': bool(auditado)}), 200
    except Exception:
        app.logger.exception('Falha ao analisar combo empresarial')
        return jsonify({'erro': 'Não foi possível concluir a análise. Atualize a solicitação antes de tentar novamente.'}), 500


# ETAPA 4.8 — entrega empresarial em lotes; chaves demonstrativas, não licenças de fabricantes.
class ErroEntregaCombo(Exception):
    pass


@app.route('/api/admin/combos/<int:id_combo>/licencas', methods=['POST'])
def entregar_licencas_combo(id_combo):
    usuario, erro = exigir_acesso(COMBO_CARGOS_ANALISE)
    if erro:
        return erro
    if not 1 <= id_combo <= 9223372036854775807:
        return jsonify({'erro':'Protocolo inválido.'}),400
    dados=request.get_json(silent=True)
    acao=dados.get('acao') if isinstance(dados,dict) else None
    if acao not in ('LIBERAR','SINCRONIZAR'):
        return jsonify({'erro':'Ação inválida.'}),400
    criadas=0
    try:
        with get_admin_db_cursor(commit=True) as cursor:
            cursor.execute('SELECT id_pedido,status,total FROM public.combo_empresarial WHERE id_combo=%s FOR UPDATE',(id_combo,))
            combo=cursor.fetchone()
            if not combo:
                return jsonify({'erro':'Combo não encontrado.'}),404
            anterior=combo['status']; pid=combo['id_pedido']
            if anterior not in ('PAGO','CONCLUIDO') or pid is None:
                raise ErroEntregaCombo('Somente combos com pagamento confirmado podem receber licenças.')
            if acao=='SINCRONIZAR' and anterior!='CONCLUIDO':
                raise ErroEntregaCombo('Conclua a liberação antes de sincronizar.')
            cursor.execute('SELECT status,total FROM public.pedido WHERE id_pedido=%s FOR UPDATE',(pid,))
            pedido=cursor.fetchone()
            if not pedido or pedido['status']!=anterior or pedido['total']!=combo['total']:
                raise ErroEntregaCombo('Pedido vinculado inconsistente. Nenhuma entrega alterada.')
            cursor.execute('SELECT status,valor FROM public.pagamento WHERE id_pedido=%s FOR UPDATE',(pid,))
            pagamentos=cursor.fetchall()
            if len(pagamentos)!=1 or pagamentos[0]['status']!='APROVADO' or pagamentos[0]['valor']!=combo['total']:
                raise ErroEntregaCombo('Pagamento aprovado não encontrado ou valor divergente.')
            cursor.execute('SELECT id_produto,quantidade,preco_unitario FROM public.combo_item WHERE id_combo=%s ORDER BY id_produto',(id_combo,))
            itens=cursor.fetchall()
            cursor.execute('SELECT id_produto,quantidade,preco_unitario FROM public.item_pedido WHERE id_pedido=%s ORDER BY id_produto',(pid,))
            if not itens or [dict(i) for i in itens]!=[dict(i) for i in cursor.fetchall()]:
                raise ErroEntregaCombo('Itens do pedido divergentes do combo.')
            esperado={i['id_produto']:int(i['quantidade']) for i in itens}
            total=sum(esperado.values())
            cursor.execute('''SELECT id_produto,COUNT(*) AS n,COUNT(unidade_combo) AS numeradas,
                MIN(unidade_combo) AS primeira,MAX(unidade_combo) AS ultima,
                COUNT(*) FILTER (WHERE status IN ('ENVIADA_EMAIL','ATIVADA')) AS liberadas,
                COUNT(*) FILTER (WHERE status='AGUARDANDO_LIBERACAO') AS aguardando
                FROM public.entrega WHERE id_pedido=%s GROUP BY id_produto''',(pid,))
            existentes={r['id_produto']:r for r in cursor.fetchall()}
            for prod,r in existentes.items():
                n=int(r['n'])
                if prod not in esperado or n!=r['numeradas'] or r['primeira']!=1 or r['ultima']!=n or n>esperado[prod]:
                    raise ErroEntregaCombo('Numeração das licenças inconsistente; solicite revisão técnica.')
                if (anterior=='PAGO' and r['aguardando']!=n) or (anterior=='CONCLUIDO' and r['liberadas']!=n):
                    raise ErroEntregaCombo('Status das licenças inconsistente; solicite revisão técnica.')
            quantidade=sum(int(r['n']) for r in existentes.values())
            if anterior=='CONCLUIDO' and quantidade!=total:
                raise ErroEntregaCombo('Combo concluído com número de licenças divergente.')
            if anterior=='PAGO':
                # Lotes técnicos de 1000, sem teto comercial. A transação do combo serializa cliques.
                from psycopg2.extras import execute_values
                linhas=[]
                for prod,qtd in esperado.items():
                    inicio=int(existentes.get(prod,{}).get('n',0))+1
                    fim=min(qtd,inicio+1000-len(linhas)-1)
                    for unidade in range(inicio,fim+1):
                        linhas.append((pid,prod,unidade,gerar_chave_esd(pid,prod),f'https://downloads.backpacktech.com.br/software/{prod}','AGUARDANDO_LIBERACAO'))
                    if len(linhas)==1000: break
                if linhas:
                    execute_values(cursor,'''INSERT INTO public.entrega (id_pedido,id_produto,unidade_combo,chave_ativacao,link_download,status) VALUES %s''',linhas,page_size=250)
                    criadas=len(linhas);quantidade+=criadas
                if quantidade==total:
                    cursor.execute("UPDATE public.entrega SET status='ENVIADA_EMAIL',data_liberacao=CURRENT_DATE WHERE id_pedido=%s AND unidade_combo IS NOT NULL AND status='AGUARDANDO_LIBERACAO'",(pid,))
                    if cursor.rowcount!=total:
                        raise ErroEntregaCombo('Quantidade de entregas liberadas divergente.')
                    cursor.execute("UPDATE public.pedido SET status='CONCLUIDO' WHERE id_pedido=%s",(pid,))
                    cursor.execute("UPDATE public.combo_empresarial SET status='CONCLUIDO' WHERE id_combo=%s",(id_combo,))
            concluido=quantidade==total
        # A fonte transacional é o Supabase. MongoDB só recebe dados após o COMMIT.
        auditado=True; sincronizado=None
        if anterior=='PAGO':
            try:
                meta={'id_pedido':pid,'id_combo':str(id_combo),'licencas_geradas_neste_lote':criadas,'licencas_geradas_total':quantidade,'licencas_esperadas':total}
                ator=_montar_ator_admin(usuario)
                auditado=bool(registrar_auditoria_nosql(entidade_sql='entrega',operacao='LIBERACAO_LOTE_COMBO',id_registro=pid,ator=ator,rota_api=_rota_atual(),resumo=f'Geração empresarial #{id_combo}',metadados=meta))
                if concluido:
                    for entidade,ident in [('combo_empresarial',id_combo),('pedido',pid)]:
                        auditado=bool(registrar_auditoria_nosql(entidade_sql=entidade,operacao='STATUS_CHANGE',id_registro=ident,ator=ator,antes={'status':'PAGO'},depois={'status':'CONCLUIDO'},rota_api=_rota_atual(),resumo='Liberação empresarial concluída',metadados=meta)) and auditado
            except Exception:
                auditado=False;app.logger.exception('Falha na auditoria de entregas empresariais')
        if concluido:
            try:
                sincronizado=sincronizar_pedido_com_mongodb_admin(pid,extras_nosql={'status_pedido_sql':'CONCLUIDO','id_combo':str(id_combo)})==total
            except Exception:
                sincronizado=False;app.logger.exception('Falha na sincronização de entregas empresariais')
        msg='Licenças liberadas na conta do cliente!' if concluido else f'{quantidade} de {total} chaves geradas. Continue a geração; a liberação ocorre quando todas estiverem prontas.'
        if acao=='SINCRONIZAR': msg='Sincronização solicitada novamente; nenhuma chave foi recriada.'
        return jsonify({'mensagem':msg,'concluido':concluido,'geradas':str(quantidade),'total':str(total),'auditoria_registrada':auditado,'mongo_sincronizado':sincronizado}),200
    except ErroEntregaCombo as e:
        return jsonify({'erro':str(e)}),409
    except Exception:
        app.logger.exception('Falha nas entregas empresariais')
        return jsonify({'erro':'Não foi possível confirmar a operação. Atualize os detalhes antes de repetir.'}),500



@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({
        "status": "ok",
        "ambiente": "producao" if IS_PRODUCTION else "desenvolvimento",
        "mensagem": "BackPack Tech API (Funcionarios) funcionando!"
    }), 200


@app.route("/", methods=["GET"])
def servir_inicio():
    return send_from_directory(FRONTEND_DIR, "login.html")


@app.route("/<path:caminho>", methods=["GET"])
def servir_frontend(caminho):
    if caminho.startswith("api/"):
        return jsonify({"erro": "Recurso não encontrado."}), 404
    caminho_normalizado = os.path.normpath(caminho)
    if caminho_normalizado.startswith("..") or os.path.isabs(caminho_normalizado):
        return jsonify({"erro": "Recurso não encontrado."}), 404
    if os.path.isfile(os.path.join(FRONTEND_DIR, caminho_normalizado)):
        return send_from_directory(FRONTEND_DIR, caminho)
    return jsonify({"erro": "Recurso não encontrado."}), 404


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.getenv("PORT", 5001)),
        debug=True
    )