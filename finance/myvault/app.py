"""
Bookmark & Notes Manager + Read Later
Backend Flask - storage pakai JSON (ringan, tanpa SQL).
"""

import json
import os
import uuid
from datetime import datetime
from urllib.parse import urljoin

from flask import Flask, jsonify, render_template, request
import requests
from bs4 import BeautifulSoup

# ==========================================
# Konfigurasi
# ==========================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
NOTES_FILE = os.path.join(DATA_DIR, "notes.json")
BOOKMARKS_FILE = os.path.join(DATA_DIR, "bookmarks.json")
ARTICLES_FILE = os.path.join(DATA_DIR, "articles.json")

app = Flask(__name__)
os.makedirs(DATA_DIR, exist_ok=True)


# ==========================================
# Helper JSON I/O (aman dari file kosong/korup)
# ==========================================
def _load(path):
    """Baca JSON. Kalau kosong/korup -> kembalikan []."""
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _save(path, data):
    """Tulis JSON secara aman (pakai file temp dulu)."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


# ==========================================
# Routes - Halaman
# ==========================================
@app.route("/")
def index():
    return render_template("index.html")


# ==========================================
# API - NOTES
# ==========================================
@app.route("/api/notes", methods=["GET"])
def get_notes():
    return jsonify(_load(NOTES_FILE))

@app.route("/api/notes", methods=["POST"])
def add_note():
    body = request.get_json(silent=True) or {}
    title = (body.get("title") or "").strip()
    content = (body.get("content") or "").strip()
    category = (body.get("category") or "todo").strip()

    if not title:
        return jsonify({"error": "Judul wajib diisi"}), 400

    note = {
        "id": str(uuid.uuid4()),
        "title": title,
        "content": content,
        "category": category,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    notes = _load(NOTES_FILE)
    notes.insert(0, note)
    _save(NOTES_FILE, notes)
    return jsonify(note), 201

@app.route("/api/notes/<note_id>", methods=["PUT"])
def edit_note(note_id):
    body = request.get_json(silent=True) or {}
    notes = _load(NOTES_FILE)
    for n in notes:
        if n["id"] == note_id:
            if "title" in body:
                n["title"] = body["title"].strip() or n["title"]
            if "content" in body:
                n["content"] = body["content"].strip()
            if "category" in body:
                n["category"] = body["category"].strip()
            _save(NOTES_FILE, notes)
            return jsonify(n)
    return jsonify({"error": "Catatan tidak ditemukan"}), 404

@app.route("/api/notes/<note_id>", methods=["DELETE"])
def delete_note(note_id):
    notes = _load(NOTES_FILE)
    new_notes = [n for n in notes if n["id"] != note_id]
    if len(new_notes) == len(notes):
        return jsonify({"error": "Catatan tidak ditemukan"}), 404
    _save(NOTES_FILE, new_notes)
    return jsonify({"ok": True})


# ==========================================
# API - BOOKMARKS
# ==========================================
@app.route("/api/bookmarks", methods=["GET"])
def get_bookmarks():
    return jsonify(_load(BOOKMARKS_FILE))

@app.route("/api/bookmarks", methods=["POST"])
def add_bookmark():
    body = request.get_json(silent=True) or {}
    title = (body.get("title") or "").strip()
    url = (body.get("url") or "").strip()

    if not title or not url:
        return jsonify({"error": "Judul dan URL wajib diisi"}), 400

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    bm = {
        "id": str(uuid.uuid4()),
        "title": title,
        "url": url,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    bookmarks = _load(BOOKMARKS_FILE)
    bookmarks.insert(0, bm)
    _save(BOOKMARKS_FILE, bookmarks)
    return jsonify(bm), 201

@app.route("/api/bookmarks/<bm_id>", methods=["DELETE"])
def delete_bookmark(bm_id):
    bookmarks = _load(BOOKMARKS_FILE)
    new_bm = [b for b in bookmarks if b["id"] != bm_id]
    if len(new_bm) == len(bookmarks):
        return jsonify({"error": "Bookmark tidak ditemukan"}), 404
    _save(BOOKMARKS_FILE, new_bm)
    return jsonify({"ok": True})


# ==========================================
# API - READ LATER (ARTICLES)
# ==========================================
@app.route("/api/articles", methods=["GET"])
def get_articles():
    return jsonify(_load(ARTICLES_FILE))

@app.route("/api/articles", methods=["POST"])
def add_article():
    body = request.get_json(silent=True) or {}
    url = (body.get("url") or "").strip()

    if not url:
        return jsonify({"error": "URL wajib diisi"}), 400

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        res = requests.get(url, headers=headers, timeout=10)
        res.raise_for_status()

        soup = BeautifulSoup(res.text, "html.parser")

        title = soup.title.string.strip() if soup.title and soup.title.string else "Artikel Tanpa Judul"

        for script in soup(["script", "style", "nav", "header", "footer", "aside"]):
            script.decompose()

        content_node = soup.find("article") or soup.body or soup
        text_content = content_node.get_text(separator="\n", strip=True)

        article = {
            "id": str(uuid.uuid4()),
            "url": url,
            "title": title,
            "content": text_content[:50000], # Batasi 50rb karakter
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }

        articles = _load(ARTICLES_FILE)
        articles.insert(0, article)
        _save(ARTICLES_FILE, articles)
        return jsonify(article), 201

    except requests.exceptions.RequestException as e:
        return jsonify({"error": f"Gagal mengambil artikel: {str(e)}"}), 500
    except Exception as e:
        return jsonify({"error": "Gagal memproses artikel"}), 500

@app.route("/api/articles/<art_id>", methods=["DELETE"])
def delete_article(art_id):
    articles = _load(ARTICLES_FILE)
    new_articles = [a for a in articles if a["id"] != art_id]
    if len(new_articles) == len(articles):
        return jsonify({"error": "Artikel tidak ditemukan"}), 404
    _save(ARTICLES_FILE, new_articles)
    return jsonify({"ok": True})


# ==========================================
# Run
# ==========================================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
