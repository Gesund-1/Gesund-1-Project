from flask import Flask, send_from_directory, jsonify
from flask_cors import CORS
from pathlib import Path
from database.database import init_db
from backend.api import api

ROOT = Path(__file__).resolve().parent
app = Flask(__name__, static_folder="frontend", static_url_path="")
CORS(app)
app.register_blueprint(api, url_prefix="/api")

@app.get("/")
def home():
    return send_from_directory(ROOT / "frontend", "index.html")

@app.get("/health")
def health():
    return jsonify({"status": "ok"})

if __name__ == "__main__":
    init_db()
    print("Finance Manager: http://127.0.0.1:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)
