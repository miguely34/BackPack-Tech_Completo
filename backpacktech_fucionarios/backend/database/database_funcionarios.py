"""
Módulo de Conexão Poliglota — Backend Painel de Funcionários e Manutenção (Porta 5001)
Projeto: BackPack Tech (Backoffice / Administração)
Bancos: PostgreSQL (Supabase - Roles: administrador / consulta) + MongoDB Atlas (PyMongo Síncrono)
"""

import os
from decimal import Decimal
from datetime import date, datetime, timezone, timedelta
from contextlib import contextmanager
import psycopg2
from psycopg2.extras import RealDictCursor
from pymongo import MongoClient, DESCENDING
from pymongo.errors import PyMongoError
from dotenv import load_dotenv

load_dotenv()

# ============================================================================
# 1. CONFIGURAÇÕES DE AMBIENTE (PAINEL DE FUNCIONÁRIOS / MANUTENÇÃO)
# ============================================================================
DATABASE_URL = os.getenv("DATABASE_URL")
DB_ADMIN_ROLE = os.getenv("DB_ADMIN_ROLE", "administrador")
DB_ANALYST_ROLE = os.getenv("DB_ANALYST_ROLE", "consulta")

MONGO_URI = os.getenv("MONGO_URI")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "backpack_tech_nosql")
MONGO_COLLECTION_SPECS = os.getenv("MONGO_COLLECTION_SPECS", "catalogo_especificacoes")
MONGO_COLLECTION_LOGS = os.getenv("MONGO_COLLECTION_LOGS", "logs_telemetria_licencas")
MONGO_COLLECTION_AUDIT = os.getenv("MONGO_COLLECTION_AUDIT", "auditoria_operacoes_db")

FUSO_BR = timezone(timedelta(hours=-3))
CAMPOS_SENSIVEIS = {"senha", "senha_hash", "password", "token", "secret"}


# ============================================================================
# 2. UTILITÁRIOS DE SANITIZAÇÃO E DIFF ANALÍTICO
# ============================================================================
def _normalizar_valor_nosql(valor):
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, datetime):
        return valor.isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, dict):
        return _sanitizar_dict(valor)
    if isinstance(valor, list):
        return [_normalizar_valor_nosql(item) for item in valor]
    return valor


def _sanitizar_dict(dados):
    if not isinstance(dados, dict):
        return dados
    limpo = {}
    for chave, valor in dados.items():
        if str(chave).lower() in CAMPOS_SENSIVEIS:
            limpo[chave] = "[PROTEGIDO]"
        else:
            limpo[chave] = _normalizar_valor_nosql(valor)
    return limpo


def calcular_diff_campos(antes: dict, depois: dict) -> tuple:
    """
    Calcula quais campos realmente mudaram entre `antes` e `depois`, gerando
    tanto a lista `campos_alterados` quanto `alteracoes_detalhadas` ({campo: {de, para}}).
    """
    if not isinstance(antes, dict) or not isinstance(depois, dict):
        return [], {}

    chaves = sorted(set(antes.keys()) | set(depois.keys()))
    campos_alterados = []
    alteracoes_detalhadas = {}

    for chave in chaves:
        v_antes = antes.get(chave)
        v_depois = depois.get(chave)
        if v_antes != v_depois:
            campos_alterados.append(chave)
            alteracoes_detalhadas[chave] = {"de": v_antes, "para": v_depois}

    return campos_alterados, alteracoes_detalhadas


# ============================================================================
# 3. CONEXÃO POSTGRESQL (SUPABASE) — GOVERNANÇA DE ROLES E AUDITORIA
# ============================================================================
def criar_conexao_postgres():
    """Abre uma conexão com o PostgreSQL no Supabase retornando dicionários."""
    if not DATABASE_URL:
        raise ValueError("Variável DATABASE_URL não encontrada no arquivo .env de Funcionários.")
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor, connect_timeout=10)


@contextmanager
def get_admin_db_cursor(commit: bool = False, modo_apenas_leitura: bool = False):
    """
    Gerenciador de contexto transacional para o Backoffice Administrativo.
    - Por padrão assume `SET ROLE administrador`.
    - Se `modo_apenas_leitura=True`, assume `SET ROLE consulta` (para indicadores e relatórios).
    - Gerencia COMMIT e ROLLBACK automaticamente, acionando as Triggers de auditoria.
    """
    conn = None
    cur = None
    try:
        conn = criar_conexao_postgres()
        cur = conn.cursor()

        role_alvo = DB_ANALYST_ROLE if modo_apenas_leitura else DB_ADMIN_ROLE
        if role_alvo:
            cur.execute(f"SET LOCAL ROLE {role_alvo};")

        yield cur

        if commit:
            conn.commit()
    except Exception as erro:
        if conn:
            conn.rollback()
        raise erro
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


def autenticar_credencial_admin(email_ou_login: str, senha_digitada: str) -> dict:
    """
    Autentica um colaborador diretamente na tabela `acesso_admin` do Supabase
    usando `extensions.crypt()` (pgcrypto / Bcrypt) e retorna seu cargo real.
    """
    with get_admin_db_cursor(commit=True) as cur:
        cur.execute(
            """
            SELECT
                id_admin,
                login_usuario,
                nome AS nome_completo,
                email,
                COALESCE(telefone, '') AS telefone,
                COALESCE(
                    UPPER(cargo),
                    CASE WHEN acesso_total_site IS TRUE THEN 'ADMINISTRADOR' ELSE 'FUNCIONARIO' END
                ) AS cargo,
                role_banco,
                acesso_total_site,
                acesso_total_db,
                ativo
            FROM public.acesso_admin
            WHERE (LOWER(email) = LOWER(%s) OR LOWER(login_usuario) = LOWER(%s))
              AND ativo = TRUE
              AND senha_hash = extensions.crypt(%s, senha_hash)
            LIMIT 1
            """,
            (email_ou_login.strip(), email_ou_login.strip(), senha_digitada)
        )
        usuario = cur.fetchone()

        if usuario:
            cur.execute(
                "UPDATE public.acesso_admin SET ultimo_acesso = NOW() WHERE id_admin = %s;",
                (usuario["id_admin"],)
            )
            return dict(usuario)

    return None


def obter_usuario_admin_por_id(id_admin: int) -> dict:
    """
    Revalida no Supabase se o colaborador ainda existe, está ativo e qual é seu cargo atual.
    """
    with get_admin_db_cursor(commit=False, modo_apenas_leitura=False) as cur:
        cur.execute(
            """
            SELECT
                id_admin,
                login_usuario,
                nome AS nome_completo,
                email,
                COALESCE(telefone, '') AS telefone,
                COALESCE(
                    UPPER(cargo),
                    CASE WHEN acesso_total_site IS TRUE THEN 'ADMINISTRADOR' ELSE 'FUNCIONARIO' END
                ) AS cargo,
                acesso_total_site,
                acesso_total_db,
                ativo
            FROM public.acesso_admin
            WHERE id_admin = %s
              AND ativo IS TRUE
            LIMIT 1
            """,
            (int(id_admin),)
        )
        usuario = cur.fetchone()
        return dict(usuario) if usuario else None


# ============================================================================
# 4. CONEXÃO MONGODB ATLAS (NOSQL) — CATÁLOGO, TELEMETRIA E AUDITORIA GERAL
# ============================================================================
_mongo_client = None
_indices_auditoria_criados = False


def obter_mongo_db():
    """Retorna a instância do banco `backpack_tech_nosql` no MongoDB Atlas."""
    global _mongo_client
    if not MONGO_URI:
        raise ValueError("Variável MONGO_URI não encontrada no arquivo .env de Funcionários.")

    if _mongo_client is None:
        _mongo_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)

    return _mongo_client[MONGO_DB_NAME]


def obter_colecao_especificacoes():
    """Retorna a coleção `catalogo_especificacoes`."""
    return obter_mongo_db()[MONGO_COLLECTION_SPECS]


def obter_colecao_telemetria():
    """Retorna a coleção `logs_telemetria_licencas`."""
    return obter_mongo_db()[MONGO_COLLECTION_LOGS]


def obter_colecao_auditoria():
    """Retorna a coleção append-only `auditoria_operacoes_db` com índices analíticos."""
    global _indices_auditoria_criados
    colecao = obter_mongo_db()[MONGO_COLLECTION_AUDIT]
    if not _indices_auditoria_criados:
        try:
            colecao.create_index([("timestamp_utc", DESCENDING)])
            colecao.create_index([("entidade_sql", 1), ("operacao", 1)])
            colecao.create_index([("origem_sistema", 1), ("ator.tipo", 1)])
            _indices_auditoria_criados = True
        except PyMongoError:
            pass
    return colecao


def registrar_auditoria_nosql(
    entidade_sql: str,
    operacao: str,
    id_registro=None,
    ator: dict = None,
    antes: dict = None,
    depois: dict = None,
    rota_api: str = "",
    resumo: str = "",
    metadados: dict = None,
    origem_sistema: str = "PAINEL_FUNCIONARIOS"
) -> bool:
    """
    Documenta toda e qualquer alteração no banco de dados em `auditoria_operacoes_db`
    no MongoDB Atlas, incluindo diff automático entre `antes` e `depois` para análises.
    """
    try:
        agora_utc = datetime.now(timezone.utc)
        agora_br = agora_utc.astimezone(FUSO_BR)

        antes_limpo = _sanitizar_dict(antes) if isinstance(antes, dict) else None
        depois_limpo = _sanitizar_dict(depois) if isinstance(depois, dict) else None
        campos_alterados, alteracoes_detalhadas = calcular_diff_campos(antes_limpo, depois_limpo)

        documento = {
            "timestamp_utc": agora_utc,
            "data_hora_br": agora_br.strftime("%d/%m/%Y %H:%M:%S"),
            "data_referencia": agora_br.strftime("%Y-%m-%d"),
            "origem_sistema": origem_sistema,
            "entidade_sql": str(entidade_sql).lower(),
            "operacao": str(operacao).upper(),
            "id_registro": str(id_registro) if id_registro is not None else None,
            "rota_api": rota_api,
            "ator": _sanitizar_dict(ator) if isinstance(ator, dict) else {"tipo": "SISTEMA"},
            "resumo": resumo,
            "campos_alterados": campos_alterados,
            "alteracoes_detalhadas": alteracoes_detalhadas,
            "antes": antes_limpo,
            "depois": depois_limpo,
            "metadados": _sanitizar_dict(metadados) if isinstance(metadados, dict) else {}
        }

        obter_colecao_auditoria().insert_one(documento)
        return True
    except PyMongoError as erro:
        print(f"[AVISO AUDITORIA NoSQL] Falha ao gravar log de {entidade_sql}/{operacao}: {erro}")
        return False


def consultar_auditoria_nosql(
    limite: int = 50,
    entidade: str = None,
    operacao: str = None,
    origem: str = None
) -> dict:
    """
    Retorna os eventos recentes e um resumo analítico (aggregation pipeline)
    da coleção `auditoria_operacoes_db`.
    """
    colecao = obter_colecao_auditoria()
    filtro = {}
    if entidade:
        filtro["entidade_sql"] = str(entidade).strip().lower()
    if operacao:
        filtro["operacao"] = str(operacao).strip().upper()
    if origem:
        filtro["origem_sistema"] = str(origem).strip().upper()

    limite = max(1, min(int(limite or 50), 200))
    eventos = []
    for doc in colecao.find(filtro, {"_id": 0}).sort("timestamp_utc", DESCENDING).limit(limite):
        if isinstance(doc.get("timestamp_utc"), datetime):
            doc["timestamp_utc"] = doc["timestamp_utc"].isoformat()
        eventos.append(doc)

    resumo_entidades = list(colecao.aggregate([
        {"$match": filtro},
        {"$group": {
            "_id": {"entidade": "$entidade_sql", "operacao": "$operacao"},
            "total": {"$sum": 1}
        }},
        {"$sort": {"total": -1}}
    ]))

    return {
        "total_filtrado": colecao.count_documents(filtro),
        "resumo_por_entidade_operacao": [
            {
                "entidade": item["_id"]["entidade"],
                "operacao": item["_id"]["operacao"],
                "total": item["total"]
            }
            for item in resumo_entidades
        ],
        "eventos": eventos
    }


# ============================================================================
# 5. FUNÇÕES DE MANUTENÇÃO POLIGLOTA (USADAS PELO PAINEL DE FUNCIONÁRIOS)
# ============================================================================
def salvar_especificacao_produto_nosql(
    id_produto_sql: int,
    nome_software: str,
    validade: str,
    requisitos_extras: dict = None
) -> bool:
    """Cria ou atualiza o documento do software em `catalogo_especificacoes`."""
    try:
        colecao = obter_colecao_especificacoes()
        dados_atualizacao = {
            "id_produto_sql": int(id_produto_sql),
            "nome_software": nome_software,
            "validade": validade
        }
        if requisitos_extras and isinstance(requisitos_extras, dict):
            dados_atualizacao.update(requisitos_extras)

        colecao.update_one(
            {"id_produto_sql": int(id_produto_sql)},
            {"$set": dados_atualizacao},
            upsert=True
        )
        return True
    except PyMongoError as erro:
        print(f"[ERRO NoSQL] Falha ao salvar especificação do produto {id_produto_sql}: {erro}")
        return False


def excluir_especificacao_produto_nosql(id_produto_sql: int) -> bool:
    """Remove a ficha técnica do MongoDB Atlas caso o produto seja excluído."""
    try:
        colecao = obter_colecao_especificacoes()
        colecao.delete_one({"id_produto_sql": int(id_produto_sql)})
        return True
    except PyMongoError as erro:
        print(f"[ERRO NoSQL] Falha ao excluir especificação do produto {id_produto_sql}: {erro}")
        return False


def buscar_telemetria_entregas_nosql(ids_entrega: list) -> dict:
    """
    Retorna um mapa {id_entrega_sql: {responsavel_liberacao, tentativas_ativacao, ultima_ativacao_em}}
    a partir do MongoDB Atlas para enriquecer a tela `entregas.html`.
    """
    if not ids_entrega:
        return {}

    try:
        colecao = obter_colecao_telemetria()
        ids_int = [int(i) for i in ids_entrega if i is not None]
        cursor = colecao.find(
            {"id_entrega_sql": {"$in": ids_int}},
            {
                "_id": 0,
                "id_entrega_sql": 1,
                "responsavel_liberacao": 1,
                "ultima_ativacao_em": 1,
                "telemetria_ativacao": 1
            }
        )
        resultado = {}
        for doc in cursor:
            id_ent = doc.get("id_entrega_sql")
            if id_ent is None:
                continue
            tel = doc.get("telemetria_ativacao") or {}
            resultado[int(id_ent)] = {
                "responsavel_liberacao": doc.get("responsavel_liberacao") or "",
                "tentativas_ativacao": int(tel.get("tentativas_ativacao", 0)),
                "ultima_ativacao_em": doc.get("ultima_ativacao_em") or ""
            }
        return resultado
    except PyMongoError as erro:
        print(f"[AVISO NoSQL] Falha ao consultar telemetria das entregas: {erro}")
        return {}


def atualizar_telemetria_entrega_nosql(
    id_entrega_sql: int,
    novo_status_sql: str,
    responsavel: str = None,
    extras: dict = None
) -> bool:
    """
    Sincroniza a coleção `logs_telemetria_licencas` no MongoDB Atlas quando um colaborador
    altera o status ou libera uma licença na tela `entregas.html`.
    """
    try:
        colecao = obter_colecao_telemetria()
        campos_set = {
            "status_licenca_sql": novo_status_sql,
            "ultima_atualizacao_admin_em": datetime.now(timezone.utc).isoformat()
        }
        if responsavel is not None:
            campos_set["responsavel_liberacao"] = responsavel
        if isinstance(extras, dict):
            campos_set.update(extras)

        colecao.update_one(
            {"id_entrega_sql": int(id_entrega_sql)},
            {"$set": campos_set}
        )
        return True
    except PyMongoError as erro:
        print(f"[ERRO NoSQL] Falha ao atualizar telemetria da entrega {id_entrega_sql}: {erro}")
        return False


def sincronizar_pedido_com_mongodb_admin(id_pedido_sql: int, extras_nosql: dict = None) -> int:
    """
    Lê a View `vw_ponte_mongodb` no Supabase e espelha o pedido/entregas no MongoDB Atlas
    sem sobrescrever o histórico de ativações já registrado pelos clientes.
    """
    documentos = []
    with get_admin_db_cursor(commit=False, modo_apenas_leitura=False) as cur:
        cur.execute(
            """
            SELECT json_pronto_para_mongodb
            FROM public.vw_ponte_mongodb
            WHERE id_pedido_sql = %s;
            """,
            (int(id_pedido_sql),)
        )
        for linha in cur.fetchall():
            pacote = linha.get("json_pronto_para_mongodb")
            if pacote:
                documentos.append(dict(pacote))

    if not documentos:
        return 0

    colecao = obter_colecao_telemetria()
    agora = datetime.now(timezone.utc).isoformat()

    # ETAPA 4.8 — lote de upserts para evitar centenas de viagens de rede.
    if isinstance(extras_nosql, dict) and extras_nosql.get('id_combo'):
        from pymongo import UpdateOne
        ids=[d.get('id_entrega_sql') for d in documentos]
        if None in ids or len(set(ids))!=len(ids):
            raise ValueError('View de telemetria retornou entregas duplicadas ou sem ID.')
        operacoes=[]
        for doc in documentos:
            padrao=doc.pop('telemetria_ativacao', {'tentativas_ativacao':0,'limite_dispositivos':1,'dispositivos_ativos':[]})
            doc['ultima_sincronizacao_sql']=agora;doc.update(extras_nosql)
            operacoes.append(UpdateOne({'id_entrega_sql':doc['id_entrega_sql']},{'$set':doc,'$setOnInsert':{'telemetria_ativacao':padrao}},upsert=True))
            if len(operacoes)==500:
                colecao.bulk_write(operacoes,ordered=False);operacoes=[]
        if operacoes:colecao.bulk_write(operacoes,ordered=False)
        return len(documentos)

    for doc in documentos:
        telemetria_padrao = doc.pop(
            "telemetria_ativacao",
            {
                "tentativas_ativacao": 0,
                "limite_dispositivos": 1,
                "dispositivos_ativos": []
            }
        )
        doc["ultima_sincronizacao_sql"] = agora
        if isinstance(extras_nosql, dict):
            doc.update(extras_nosql)

        colecao.update_one(
            {"id_entrega_sql": doc.get("id_entrega_sql")},
            {
                "$set": doc,
                "$setOnInsert": {"telemetria_ativacao": telemetria_padrao}
            },
            upsert=True
        )

    return len(documentos)


# ============================================================================
# 6. AUTOTESTE DE CONEXÃO ADMINISTRATIVA
# ============================================================================
def testar_conexoes_admin():
    print("=" * 65)
    print("TESTE DE CONEXÃO — BACKEND FUNCIONÁRIOS / MANUTENÇÃO (PORTA 5001)")
    print("=" * 65)

    try:
        with get_admin_db_cursor(commit=False, modo_apenas_leitura=False) as cur:
            cur.execute("SELECT current_user, current_database();")
            info = cur.fetchone()
            cur.execute("SELECT COUNT(*) AS total_admins FROM public.acesso_admin;")
            total_admins = cur.fetchone()["total_admins"]
            cur.execute("SELECT COUNT(*) AS total_logs_auditoria FROM public.auditoria_log;")
            total_auditoria = cur.fetchone()["total_logs_auditoria"]

        print("[OK] Supabase (PostgreSQL Admin) conectado!")
        print(f"     -> Banco: {info['current_database']} | Role ativa: {info['current_user']}")
        print(f"     -> Credenciais em 'acesso_admin': {total_admins}")
        print(f"     -> Registros em 'auditoria_log': {total_auditoria}")
    except Exception as e:
        print(f"[ERRO] Falha ao conectar no Supabase como Administrador: {e}")

    try:
        db_mongo = obter_mongo_db()
        db_mongo.command("ping")
        total_specs = obter_colecao_especificacoes().count_documents({})
        total_logs = obter_colecao_telemetria().count_documents({})
        total_audit = obter_colecao_auditoria().count_documents({})

        print("[OK] MongoDB Atlas (Backoffice) conectado!")
        print(f"     -> Database NoSQL: {MONGO_DB_NAME}")
        print(f"     -> Fichas técnicas ('{MONGO_COLLECTION_SPECS}'): {total_specs}")
        print(f"     -> Logs de licenças ('{MONGO_COLLECTION_LOGS}'): {total_logs}")
        print(f"     -> Auditoria geral ('{MONGO_COLLECTION_AUDIT}'): {total_audit}")
    except Exception as e:
        print(f"[ERRO] Falha ao conectar no MongoDB Atlas: {e}")

    print("=" * 65)


if __name__ == "__main__":
    testar_conexoes_admin()