"""
Módulo de Conexão Poliglota — Backend Loja de Clientes (Porta 5000 / Render)
Projeto: BackPack Tech (E-commerce ESD de Licenças de Software)
Bancos: PostgreSQL (Supabase - Role: operador) + MongoDB Atlas (PyMongo Síncrono)
"""

import os
import re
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
# 1. CONFIGURAÇÕES DE AMBIENTE (LOJA DE CLIENTES)
# ============================================================================
DATABASE_URL = os.getenv("DATABASE_URL")
DB_DEFAULT_ROLE = os.getenv("DB_DEFAULT_ROLE", "operador")

MONGO_URI = os.getenv("MONGO_URI")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "backpack_tech_nosql")
MONGO_COLLECTION_SPECS = os.getenv("MONGO_COLLECTION_SPECS", "catalogo_especificacoes")
MONGO_COLLECTION_LOGS = os.getenv("MONGO_COLLECTION_LOGS", "logs_telemetria_licencas")
MONGO_COLLECTION_AUDIT = os.getenv("MONGO_COLLECTION_AUDIT", "auditoria_operacoes_db")

FUSO_BR = timezone(timedelta(hours=-3))
CAMPOS_SENSIVEIS = {"senha", "senha_hash", "password", "token", "secret"}


# ============================================================================
# 2. UTILITÁRIOS DE HIGIENIZAÇÃO E SERIALIZAÇÃO ANALÍTICA
# ============================================================================
def limpar_apenas_numeros(valor: str) -> str:
    """Remove caracteres não numéricos de CPF e telefone."""
    if not valor:
        return ""
    return re.sub(r"\D", "", str(valor))


def _normalizar_valor_nosql(valor):
    """Converte tipos SQL (Decimal, date, datetime) para formatos nativos do MongoDB."""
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
    """Remove ou mascara campos sensíveis (como senhas) antes de salvar na auditoria NoSQL."""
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
    Compara o estado anterior e posterior de um registro SQL e retorna:
    - lista de nomes dos campos alterados
    - dicionário detalhado {campo: {"de": valor_antigo, "para": valor_novo}}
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
# 3. CONEXÃO POSTGRESQL (SUPABASE) — TRANSAÇÕES ACID E ROLE 'operador'
# ============================================================================
def criar_conexao_postgres():
    """Abre conexão com o PostgreSQL no Supabase retornando dicionários."""
    if not DATABASE_URL:
        raise ValueError("Variável DATABASE_URL não encontrada no arquivo .env da Loja de Clientes.")
    return psycopg2.connect(
        DATABASE_URL,
        cursor_factory=RealDictCursor,
        connect_timeout=10
    )


@contextmanager
def get_db_cursor(commit: bool = False, aplicar_role: bool = True):
    """
    Gerenciador de contexto transacional (ACID) para o Supabase.
    - Aplica SET LOCAL ROLE operador por padrão (compatível com Pooler 5432 e 6543 no Render).
    - Executa COMMIT ao final se commit=True, ou ROLLBACK imediato em caso de erro.
    """
    conn = None
    cur = None
    try:
        conn = criar_conexao_postgres()
        cur = conn.cursor()

        if aplicar_role and DB_DEFAULT_ROLE:
            cur.execute(f"SET LOCAL ROLE {DB_DEFAULT_ROLE};")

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


# ============================================================================
# 4. CONEXÃO MONGODB ATLAS (NOSQL) — CATÁLOGO, TELEMETRIA E AUDITORIA GERAL
# ============================================================================
_mongo_client = None
_indices_auditoria_criados = False


def obter_mongo_db():
    """Retorna a instância do banco `backpack_tech_nosql` no MongoDB Atlas."""
    global _mongo_client
    if not MONGO_URI:
        raise ValueError("Variável MONGO_URI não encontrada no arquivo .env da Loja de Clientes.")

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
    """Retorna a coleção append-only `auditoria_operacoes_db` para logs analíticos."""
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
    origem_sistema: str = "LOJA_CLIENTES"
) -> bool:
    """
    Documenta toda e qualquer alteração/evento relevante no banco de dados em
    `auditoria_operacoes_db` (MongoDB Atlas) com diff automático entre `antes` e `depois`
    para consultas analíticas detalhadas.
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


# ============================================================================
# 5. INTEGRAÇÃO POLIGLOTA (SUPABASE <-> MONGODB ATLAS)
# ============================================================================
def buscar_ficha_tecnica_nosql(id_produto_sql: int) -> dict:
    """
    Busca os requisitos técnicos polimórficos do software em `catalogo_especificacoes`.
    """
    try:
        colecao = obter_colecao_especificacoes()
        documento = colecao.find_one(
            {"id_produto_sql": int(id_produto_sql)},
            {"_id": 0}
        )
        return documento or {}
    except PyMongoError as erro:
        print(f"[AVISO NoSQL] Falha ao consultar ficha técnica do produto {id_produto_sql}: {erro}")
        return {}


def sincronizar_venda_com_mongodb(id_pedido_sql: int, extras_nosql: dict = None) -> int:
    """
    Lê a View `vw_ponte_mongodb` no Supabase após o COMMIT de um pedido/pagamento
    e cria/atualiza automaticamente os documentos em `logs_telemetria_licencas`
    sem sobrescrever histórico prévio de ativações.
    """
    documentos_para_inserir = []

    with get_db_cursor(commit=False, aplicar_role=False) as cur:
        cur.execute(
            """
            SELECT json_pronto_para_mongodb
            FROM public.vw_ponte_mongodb
            WHERE id_pedido_sql = %s;
            """,
            (int(id_pedido_sql),)
        )
        linhas = cur.fetchall()
        for linha in linhas:
            pacote = linha.get("json_pronto_para_mongodb")
            if pacote:
                documentos_para_inserir.append(dict(pacote))

    if not documentos_para_inserir:
        return 0

    colecao_logs = obter_colecao_telemetria()
    agora = datetime.now(timezone.utc).isoformat()

    for doc in documentos_para_inserir:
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

        colecao_logs.update_one(
            {"id_entrega_sql": doc.get("id_entrega_sql")},
            {
                "$set": doc,
                "$setOnInsert": {"telemetria_ativacao": telemetria_padrao}
            },
            upsert=True
        )

    return len(documentos_para_inserir)


def buscar_telemetria_licencas_nosql(ids_entrega: list) -> dict:
    """
    Retorna um mapa {id_entrega_sql: telemetria_ativacao} a partir do MongoDB Atlas
    para enriquecer a tela `minha-conta.html`.
    """
    if not ids_entrega:
        return {}

    try:
        colecao = obter_colecao_telemetria()
        ids_int = [int(i) for i in ids_entrega if i is not None]
        cursor = colecao.find(
            {"id_entrega_sql": {"$in": ids_int}},
            {"_id": 0, "id_entrega_sql": 1, "telemetria_ativacao": 1}
        )
        return {
            doc["id_entrega_sql"]: doc.get("telemetria_ativacao", {})
            for doc in cursor
            if "id_entrega_sql" in doc
        }
    except PyMongoError as erro:
        print(f"[AVISO NoSQL] Falha ao consultar telemetria de licenças: {erro}")
        return {}


def registrar_telemetria_licenca_nosql(
    id_entrega_sql: int,
    ip_cliente: str,
    user_agent: str,
    acao: str = "COPIA_ATIVACAO_CHAVE",
    dados_fallback: dict = None
) -> dict:
    """
    Registra automaticamente no MongoDB Atlas cada acesso/cópia/ativação da chave ESD:
    - Incrementa `telemetria_ativacao.tentativas_ativacao` ($inc)
    - Anexa o evento em `telemetria_ativacao.dispositivos_ativos` ($push)
    """
    try:
        colecao = obter_colecao_telemetria()
        agora = datetime.now(timezone.utc).isoformat()

        evento_dispositivo = {
            "acao": acao,
            "ip_origem": str(ip_cliente or "desconhecido"),
            "navegador_so": str(user_agent or "desconhecido")[:180],
            "status_validacao": "CHAVE_INTEGRA",
            "data_evento": agora
        }

        if dados_fallback:
            colecao.update_one(
                {"id_entrega_sql": int(id_entrega_sql)},
                {
                    "$setOnInsert": {
                        "id_entrega_sql": int(id_entrega_sql),
                        "id_pedido_sql": dados_fallback.get("id_pedido_sql"),
                        "id_produto_sql": dados_fallback.get("id_produto_sql"),
                        "software": dados_fallback.get("software"),
                        "chave_ativacao": dados_fallback.get("chave_ativacao"),
                        "status_licenca_sql": dados_fallback.get("status_licenca_sql", "ATIVADA"),
                        "telemetria_ativacao": {
                            "tentativas_ativacao": 0,
                            "limite_dispositivos": 1,
                            "dispositivos_ativos": []
                        }
                    }
                },
                upsert=True
            )

        colecao.update_one(
            {"id_entrega_sql": int(id_entrega_sql)},
            {
                "$inc": {"telemetria_ativacao.tentativas_ativacao": 1},
                "$push": {"telemetria_ativacao.dispositivos_ativos": evento_dispositivo},
                "$set": {"ultima_ativacao_em": agora}
            }
        )

        atualizado = colecao.find_one(
            {"id_entrega_sql": int(id_entrega_sql)},
            {"_id": 0, "telemetria_ativacao": 1}
        )
        return (atualizado or {}).get("telemetria_ativacao", {})
    except PyMongoError as erro:
        print(f"[AVISO NoSQL] Falha ao registrar telemetria da entrega {id_entrega_sql}: {erro}")
        return {}


# ============================================================================
# 6. AUTOTESTE DE CONEXÃO (EXECUTAR: python database_clientes.py)
# ============================================================================
def testar_conexoes_loja():
    print("=" * 65)
    print("TESTE DE CONEXÃO — BACKEND LOJA DE CLIENTES (PORTA 5000)")
    print("=" * 65)

    try:
        with get_db_cursor(commit=False, aplicar_role=True) as cur:
            cur.execute("SELECT current_user, current_database();")
            info_sql = cur.fetchone()
            cur.execute("SELECT COUNT(*) AS total_produtos FROM produto;")
            total_prod = cur.fetchone()["total_produtos"]

        print("[OK] Supabase (PostgreSQL) conectado!")
        print(f"     -> Banco: {info_sql['current_database']} | Role ativa: {info_sql['current_user']}")
        print(f"     -> Produtos visíveis na vitrine: {total_prod}")
    except Exception as e:
        print(f"[ERRO] Falha ao conectar no Supabase (PostgreSQL): {e}")

    try:
        db_mongo = obter_mongo_db()
        db_mongo.command("ping")
        total_specs = obter_colecao_especificacoes().count_documents({})
        total_logs = obter_colecao_telemetria().count_documents({})
        total_audit = obter_colecao_auditoria().count_documents({})

        print("[OK] MongoDB Atlas conectado!")
        print(f"     -> Database NoSQL: {MONGO_DB_NAME}")
        print(f"     -> Documentos em '{MONGO_COLLECTION_SPECS}': {total_specs}")
        print(f"     -> Documentos em '{MONGO_COLLECTION_LOGS}': {total_logs}")
        print(f"     -> Documentos em '{MONGO_COLLECTION_AUDIT}': {total_audit}")
    except Exception as e:
        print(f"[ERRO] Falha ao conectar no MongoDB Atlas: {e}")

    print("=" * 65)


if __name__ == "__main__":
    testar_conexoes_loja()