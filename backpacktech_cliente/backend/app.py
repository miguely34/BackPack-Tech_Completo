import os
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "frontend"))

EM_PRODUCAO = (
    os.getenv("RENDER", "").lower() == "true"
    or os.getenv("FLASK_ENV", "").lower() == "production"
    or os.getenv("SESSION_COOKIE_SECURE", "").lower() == "true"
)

app = Flask(__name__)

# Garante leitura correta de HTTPS e IP real atrás do proxy reverso do Render
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

chave = os.getenv("SECRET_KEY")
if not chave:
    raise RuntimeError("SECRET_KEY não configurada no .env ou nas variáveis do Render")

app.config["SECRET_KEY"] = chave
app.config["SESSION_COOKIE_NAME"] = "session_clientes"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = EM_PRODUCAO

# CORS mantém compatibilidade com desenvolvimento local (Live Server na porta 5500)
origens_cors = [
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "http://127.0.0.1:5000",
    "http://localhost:5000"
]
origem_extra = os.getenv("FRONTEND_ORIGIN", "").strip()
if origem_extra:
    origens_cors.append(origem_extra)

CORS(
    app,
    origins=origens_cors,
    supports_credentials=True
)

# Importa as rotas da API dos clientes (/api/...)
from routes.clientes import clientes_bp

app.register_blueprint(clientes_bp)


@app.route("/api/health", methods=["GET"])
def healthcheck():
    return jsonify({
        "status": "ok",
        "mensagem": "BackPack Tech API (Clientes) funcionando!",
        "ambiente": "producao" if EM_PRODUCAO else "desenvolvimento"
    }), 200


@app.route("/", methods=["GET"])
def inicio():
    if os.path.isdir(FRONTEND_DIR):
        return send_from_directory(FRONTEND_DIR, "index.html")
    return jsonify({
        "mensagem": "BackPack Tech API (Clientes) funcionando!"
    }), 200


@app.route("/<path:caminho>", methods=["GET"])
def servir_frontend(caminho):
    if caminho.startswith("api/"):
        return jsonify({"erro": "Rota da API não encontrada."}), 404

    arquivo_alvo = os.path.abspath(os.path.join(FRONTEND_DIR, caminho))
    if not arquivo_alvo.startswith(FRONTEND_DIR + os.sep):
        return jsonify({"erro": "Acesso não permitido."}), 403

    if os.path.isfile(arquivo_alvo):
        return send_from_directory(FRONTEND_DIR, caminho)

    return jsonify({"erro": "Recurso não encontrado."}), 404


if __name__ == "__main__":
    app.run(
        host="0.0.0.0" if EM_PRODUCAO else "127.0.0.1",
        port=int(os.getenv("PORT", 5000)),
        debug=not EM_PRODUCAO
    )