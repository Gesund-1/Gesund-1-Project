# transfer.py — Termux File Manager (Hardened, tanpa API Key)
import os
import threading
import subprocess
import time
import re
import hashlib
from flask import Flask, render_template_string, request, send_from_directory, jsonify
from colorama import Fore, init
from collections import defaultdict

init(autoreset=True)

# ================== KONFIGURASI ==================
app = Flask(__name__)

# ---- CORS (biar bisa di-fetch dari Vercel / domain lain) ----
@app.after_request
def add_cors(resp):
    origin = request.headers.get("Origin", "*")
    resp.headers['Access-Control-Allow-Origin'] = origin
    resp.headers['Access-Control-Allow-Methods'] = 'GET, POST, DELETE, OPTIONS'
    resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    resp.headers['Access-Control-Allow-Credentials'] = 'true'
    return resp

@app.route('/api/files', methods=['OPTIONS'])
@app.route('/api/upload', methods=['OPTIONS'])
@app.route('/api/delete/<path:filename>', methods=['OPTIONS'])
@app.route('/api/serveo', methods=['OPTIONS'])
@app.route('/download/<path:filename>', methods=['OPTIONS'])
def cors_preflight(**kwargs):
    return '', 204
# -------------------------------------------------------------

# ---- FOLDER UPLOAD (pindah ke folder aman, bukan Disk/shared) ----
UPLOAD_FOLDER = os.environ.get(
    "UPLOAD_FOLDER",
    os.path.join(os.path.expanduser("~"), "termux", "Disk", "shared")
)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024  # 20 MB

# ---- WHITELIST EXTENSION (blokir .sh, .apk, .termux, dll) ----
ALLOWED_EXT = {
    # Gambar
    '.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.svg',
    # Dokumen
    '.pdf', '.txt', '.md', '.csv', '.json', '.xml',
    '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
    # Arsip
    '.zip', '.rar', '.7z', '.tar', '.gz',
    # Media
    '.mp3', '.wav', '.ogg', '.mp4', '.webm', '.mkv',
    # Web
    '.html', '.css', '.js'
}

# ---- Rate limit (in-memory) ----
RATE_LOG = defaultdict(list)       # {ip: [timestamp, ...]}
RATE_WINDOW = 60                   # detik
RATE_MAX_UPLOAD = 10               # max upload per menit per IP

PORT = 5003
SERVEO_SUBDOMAIN = "shr"

# ================== STATE SERVEO ==================
SERVEO_STATE = {
    "status": "pending",
    "url": None,
    "log": ""
}
SERVEO_LOG_LINES = []
MAX_LOG_LINES = 50

IP_SALT = "gs6evdidtu3uegr8dhjeigr83hev"   # ganti dengan random string


def _append_serveo_log(line):
    SERVEO_LOG_LINES.append(line)
    if len(SERVEO_LOG_LINES) > MAX_LOG_LINES:
        del SERVEO_LOG_LINES[:len(SERVEO_LOG_LINES) - MAX_LOG_LINES]
    SERVEO_STATE["log"] = "\n".join(SERVEO_LOG_LINES)


# ================== HELPER ==================
def get_readable_size(size):
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} TB"


def ensure_folder():
    if not os.path.exists(UPLOAD_FOLDER):
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def dapatkan_ip(req):
    ip = (req.headers.get("CF-Connecting-IP") or
          req.headers.get("X-Real-IP") or
          req.headers.get("X-Forwarded-For") or
          req.remote_addr or "unknown")
    return ip.split(",")[0].strip()


def hash_ip(ip):
    return hashlib.sha256((ip + IP_SALT).encode()).hexdigest()[:16]


def cek_rate_limit(ip):
    now = time.time()
    RATE_LOG[ip] = [t for t in RATE_LOG[ip] if now - t < RATE_WINDOW]
    if len(RATE_LOG[ip]) >= RATE_MAX_UPLOAD:
        return False
    RATE_LOG[ip].append(now)
    return True


def cek_path_aman(filename):
    """Return absolute path kalau aman, None kalau bahaya (path traversal)."""
    if not filename:
        return None
    filename = filename.replace("\x00", "")
    filename = os.path.basename(filename)
    if not filename or filename in (".", ".."):
        return None
    full = os.path.realpath(os.path.join(UPLOAD_FOLDER, filename))
    root = os.path.realpath(UPLOAD_FOLDER)
    if not full.startswith(root + os.sep) and full != root:
        return None
    return full


# ================== HTML TEMPLATE (sama seperti versi lama) ==================
INDEX_HTML = r"""
<!doctype html>
<html lang="id">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Termux File Manager (Local)</title>
    <style>
        body { font-family: sans-serif; max-width: 800px; margin: 20px auto; padding: 0 20px; background: #f4f4f9; }
        h1 { color: #333; text-align: center; }
        .container { background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,.1); }
        .serveo-panel { background: linear-gradient(135deg, #1e1e2e, #2a2a40); color: #e0e0e0; padding: 15px; border-radius: 8px; margin-bottom: 20px; font-family: monospace; }
        .serveo-panel h3 { margin: 0 0 10px; color: #7fd1ff; font-family: sans-serif; font-size: 15px; }
        .serveo-status { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; font-size: 13px; }
        .dot { width: 10px; height: 10px; border-radius: 50%; background: #888; display: inline-block; flex-shrink: 0; }
        .dot.online { background: #4CAF50; box-shadow: 0 0 8px #4CAF50; }
        .dot.offline { background: #e53935; }
        .dot.pending { background: #ffb300; animation: pulse 1s infinite; }
        @keyframes pulse { 0%,100%{opacity:1;} 50%{opacity:.4;} }
        .serveo-url { display: block; background: #0d0d15; padding: 10px; border-radius: 6px; color: #7fd1ff; word-break: break-all; font-size: 13px; text-decoration: none; margin-top: 6px; }
        .serveo-url:hover { background: #15152a; }
        .serveo-log { background: #0d0d15; padding: 8px; border-radius: 6px; max-height: 120px; overflow-y: auto; font-size: 11px; color: #9aa0a6; margin-top: 8px; white-space: pre-wrap; line-height: 1.4; }
        .serveo-actions { margin-top: 10px; display: flex; gap: 8px; }
        .serveo-actions button { background: #2a2a40; color: #7fd1ff; border: 1px solid #3a3a5a; padding: 6px 12px; border-radius: 4px; cursor: pointer; font-size: 12px; }
        .serveo-actions button:hover { background: #3a3a5a; }
        .upload-section { background: #eef; padding: 15px; border-radius: 5px; margin-bottom: 20px; }
        .drop-zone { border: 2px dashed #008CBA; border-radius: 8px; padding: 30px; text-align: center; cursor: pointer; background: #f8f9fa; transition: all .3s; }
        .drop-zone.dragover { background: #e3f2fd; border-color: #4CAF50; }
        .drop-zone .text { color: #666; font-size: 16px; }
        .drop-zone .sub-text { color: #999; font-size: 12px; margin-top: 5px; }
        table { width: 100%; border-collapse: collapse; margin-top: 20px; }
        th, td { text-align: left; padding: 12px; border-bottom: 1px solid #ddd; }
        th { background: #f2f2f2; }
        .btn-download { background: #4CAF50; color: white; padding: 6px 12px; border: none; border-radius: 4px; cursor: pointer; font-size: 14px; }
        .btn-delete { background: #e53935; color: white; padding: 6px 12px; border: none; border-radius: 4px; cursor: pointer; margin-left: 5px; font-size: 14px; }
        .footer { text-align: center; margin-top: 30px; color: #888; font-size: .8em; }
        .loader { display: none; color: #008CBA; }
        .empty { text-align: center; color: #999; padding: 20px; }
        .toast { position: fixed; top: 20px; right: 20px; background: #333; color: #fff; padding: 10px 16px; border-radius: 6px; opacity: 0; transition: opacity .3s; z-index: 9999; pointer-events: none; }
        .toast.show { opacity: 1; }
        .toast.error { background: #e53935; }
        .toast.success { background: #43a047; }
        @media (max-width: 600px) { .drop-zone { padding: 20px; } table { font-size: 14px; } td, th { padding: 8px; } }
    </style>
</head>
<body>
    <h1>Termux File Manager</h1>

    <div class="serveo-panel">
        <h3>&#127760; Serveo Tunnel Status</h3>
        <div class="serveo-status">
            <span id="serveoDot" class="dot pending"></span>
            <span id="serveoStatusText">Menghubungkan...</span>
        </div>
        <a id="serveoUrl" class="serveo-url" style="display:none;" href="#" target="_blank" rel="noopener"></a>
        <div id="serveoLog" class="serveo-log">Menunggu log serveo...</div>
        <div class="serveo-actions">
            <button type="button" onclick="refreshServeo()">Refresh</button>
            <button type="button" onclick="copyServeoUrl()">Copy URL</button>
        </div>
    </div>

    <div class="container">
        <div class="upload-section">
            <h3>Upload File</h3>
            <form id="uploadForm" enctype="multipart/form-data" onsubmit="return false;">
                <div id="dropZone" class="drop-zone">
                    <div class="text">Drag &amp; drop file di sini</div>
                    <div class="sub-text">Atau klik untuk memilih file (maks 20 MB)</div>
                    <input type="file" id="fileInput" name="file" style="display:none;">
                </div>
                <div style="text-align:center;">
                    <span id="loader" class="loader">Uploading...</span>
                </div>
            </form>
        </div>

        <h3>File Tersimpan</h3>
        <p style="font-size:.8em;color:#666;">Lokasi: <span id="folderPath">-</span></p>
        <div id="fileListContainer"><p class="empty">Memuat...</p></div>
    </div>
    <div class="footer">Running on Termux via Flask + Serveo Tunnel</div>
    <div id="toast" class="toast"></div>

    <script>
        function toast(msg, type) {
            var el = document.getElementById('toast');
            el.textContent = msg;
            el.className = 'toast show ' + (type || '');
            clearTimeout(el._t);
            el._t = setTimeout(function(){ el.className = 'toast ' + (type || ''); }, 2500);
        }
        function escapeHtml(s) {
            return String(s).replace(/[&<>"']/g, function(c){
                return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c];
            });
        }

        async function loadFiles() {
            var box = document.getElementById('fileListContainer');
            try {
                var res = await fetch('/api/files', { cache: 'no-store' });
                var data = await res.json();
                document.getElementById('folderPath').textContent = data.folder || '-';
                if (!data.files || !data.files.length) {
                    box.innerHTML = '<p class="empty">Belum ada file.</p>';
                    return;
                }
                var rows = '';
                data.files.forEach(function(f){
                    var enc = encodeURIComponent(f.name);
                    var safe = escapeHtml(f.name).replace(/'/g, "\\'");
                    rows += '<tr><td>' + escapeHtml(f.name) + '</td><td>' + escapeHtml(f.size) + '</td><td>' +
                        '<button class="btn-download" onclick="downloadFile(\'' + enc + '\',\'' + safe + '\')">Download</button>' +
                        '<button class="btn-delete" onclick="deleteFile(\'' + enc + '\',\'' + safe + '\')">Hapus</button>' +
                    '</td></tr>';
                });
                box.innerHTML = '<table><thead><tr><th>Nama</th><th>Ukuran</th><th>Aksi</th></tr></thead><tbody>' + rows + '</tbody></table>';
            } catch (err) {
                box.innerHTML = '<p class="empty" style="color:#e53935;">Gagal: ' + escapeHtml(err.message) + '</p>';
            }
        }

        function downloadFile(enc, name) {
            window.location.href = '/download/' + enc;
            toast('Download: ' + name, 'success');
        }
        async function deleteFile(enc, name) {
            if (!confirm('Hapus "' + name + '"?')) return;
            try {
                var res = await fetch('/api/delete/' + enc, { method: 'DELETE' });
                var data = await res.json();
                if (!res.ok || !data.ok) throw new Error(data.error || 'gagal');
                toast('Terhapus: ' + name, 'success');
                loadFiles();
            } catch (err) { toast('Error: ' + err.message, 'error'); }
        }
        async function uploadFile(file) {
            if (!file) return;
            var form = new FormData();
            form.append('file', file);
            document.getElementById('loader').style.display = 'inline';
            try {
                var res = await fetch('/api/upload', { method: 'POST', body: form });
                var data = await res.json();
                if (!res.ok || !data.ok) throw new Error(data.error || 'gagal');
                toast('Upload: ' + data.name, 'success');
                loadFiles();
            } catch (err) { toast('Upload error: ' + err.message, 'error'); }
            finally {
                document.getElementById('loader').style.display = 'none';
                document.getElementById('fileInput').value = '';
            }
        }

        var lastServeoUrl = '';
        async function refreshServeo() {
            try {
                var res = await fetch('/api/serveo', { cache: 'no-store' });
                var data = await res.json();
                var dot = document.getElementById('serveoDot');
                var txt = document.getElementById('serveoStatusText');
                var urlEl = document.getElementById('serveoUrl');
                var logEl = document.getElementById('serveoLog');
                if (data.status === 'online' && data.url) {
                    dot.className = 'dot online';
                    txt.textContent = 'Online - tunnel aktif';
                    urlEl.style.display = 'block';
                    urlEl.textContent = data.url;
                    urlEl.href = data.url;
                    lastServeoUrl = data.url;
                } else if (data.status === 'pending') {
                    dot.className = 'dot pending';
                    txt.textContent = 'Menunggu URL dari Serveo...';
                    urlEl.style.display = 'none';
                } else {
                    dot.className = 'dot offline';
                    txt.textContent = 'Offline - tunnel tidak aktif';
                    urlEl.style.display = 'none';
                }
                if (data.log) {
                    logEl.textContent = data.log;
                    logEl.scrollTop = logEl.scrollHeight;
                }
            } catch (err) {
                document.getElementById('serveoDot').className = 'dot offline';
                document.getElementById('serveoStatusText').textContent = 'Error: ' + err.message;
            }
        }
        function copyServeoUrl() {
            if (!lastServeoUrl) { toast('URL belum tersedia', 'error'); return; }
            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(lastServeoUrl).then(function(){ toast('URL dicopy', 'success'); });
            } else {
                var ta = document.createElement('textarea');
                ta.value = lastServeoUrl;
                document.body.appendChild(ta);
                ta.select();
                try { document.execCommand('copy'); toast('URL dicopy', 'success'); } catch(e) {}
                document.body.removeChild(ta);
            }
        }

        document.addEventListener('DOMContentLoaded', function(){
            var dz = document.getElementById('dropZone');
            var fi = document.getElementById('fileInput');
            dz.addEventListener('dragover', function(e){ e.preventDefault(); dz.classList.add('dragover'); });
            dz.addEventListener('dragleave', function(e){ e.preventDefault(); dz.classList.remove('dragover'); });
            dz.addEventListener('drop', function(e){
                e.preventDefault(); dz.classList.remove('dragover');
                if (e.dataTransfer.files.length) uploadFile(e.dataTransfer.files[0]);
            });
            dz.addEventListener('click', function(){ fi.click(); });
            fi.addEventListener('change', function(){ if (this.files.length) uploadFile(this.files[0]); });

            var isMobile = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
            document.querySelector('.drop-zone .text').textContent = isMobile ? 'Tap untuk pilih file' : 'Drag & drop file di sini';

            loadFiles();
            refreshServeo();
            setInterval(refreshServeo, 5000);
        });
    </script>
</body>
</html>
"""


# ================== ROUTE HTML ==================
@app.route('/')
def index():
    return render_template_string(INDEX_HTML)


# ================== API: FILES ==================
@app.route('/api/files')
def api_files():
    ensure_folder()
    files = []
    try:
        for filename in os.listdir(UPLOAD_FOLDER):
            path = os.path.join(UPLOAD_FOLDER, filename)
            if os.path.isfile(path):
                files.append({
                    'name': filename,
                    'size': get_readable_size(os.path.getsize(path))
                })
    except Exception as e:
        return jsonify({"folder": UPLOAD_FOLDER, "files": [], "error": str(e)}), 500
    files = sorted(files, key=lambda k: k['name'].lower())
    return jsonify({"folder": UPLOAD_FOLDER, "files": files, "total": len(files)})


# ================== API: UPLOAD ==================
@app.route('/api/upload', methods=['POST'])
def api_upload():
    ensure_folder()

    # Rate limit
    ip = dapatkan_ip(request)
    if not cek_rate_limit(ip):
        return jsonify({"ok": False, "error": "Terlalu banyak upload, coba lagi nanti"}), 429

    if 'file' not in request.files:
        return jsonify({"ok": False, "error": "No file part"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"ok": False, "error": "Empty filename"}), 400

    # Cek extension whitelist
    safe_name = os.path.basename(file.filename).replace("\x00", "")
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in ALLOWED_EXT:
        print(Fore.RED + f"\n[Web] ❌ DITOLAK: {safe_name} (ext {ext} tidak diizinkan) dari {hash_ip(ip)}")
        return jsonify({
            "ok": False,
            "error": f"Tipe file '{ext}' tidak diizinkan"
        }), 400

    # Cek nama file gak aneh-aneh
    if not safe_name or safe_name in (".", "..") or "/" in safe_name or "\\" in safe_name:
        return jsonify({"ok": False, "error": "Nama file tidak valid"}), 400

    try:
        target = os.path.join(UPLOAD_FOLDER, safe_name)
        # Pastikan target di dalam UPLOAD_FOLDER
        if not os.path.realpath(target).startswith(os.path.realpath(UPLOAD_FOLDER) + os.sep):
            return jsonify({"ok": False, "error": "Path tidak valid"}), 400

        file.save(target)
        size = get_readable_size(os.path.getsize(target))
        print(Fore.GREEN + f"\n[Web] ✅ Upload: {safe_name} ({size}) dari {hash_ip(ip)}")
        return jsonify({"ok": True, "name": safe_name})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


# ================== API: DOWNLOAD ==================
@app.route('/download/<path:filename>')
def download_file(filename):
    safe_path = cek_path_aman(filename)
    if not safe_path or not os.path.isfile(safe_path):
        return jsonify({"ok": False, "error": "File tidak ditemukan"}), 404
    print(Fore.GREEN + f"\n[Web] ⬇️  Download: {os.path.basename(safe_path)}")
    return send_from_directory(
        UPLOAD_FOLDER,
        os.path.basename(safe_path),
        as_attachment=True
    )


# ================== API: DELETE ==================
@app.route('/api/delete/<path:filename>', methods=['DELETE'])
def api_delete(filename):
    safe_path = cek_path_aman(filename)
    if not safe_path or not os.path.exists(safe_path):
        return jsonify({"ok": False, "error": "File tidak ditemukan"}), 404
    try:
        os.remove(safe_path)
        print(Fore.RED + f"\n[Web] 🗑️  Hapus: {os.path.basename(safe_path)}")
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


# ================== API: SERVEO STATUS ==================
@app.route('/api/serveo')
def api_serveo():
    # Balikin status + URL (untuk UI), TAPI TANPA log (biar gak bocor)
    return jsonify({
        "status": SERVEO_STATE["status"],
        "url": SERVEO_STATE["url"]
    })


# ================== FLASK THREAD ==================
def run_flask():
    import logging
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    app.run(host='0.0.0.0', port=PORT, debug=False, use_reloader=False)


# ================== MAIN ==================
def start_web_server():
    print(Fore.YELLOW + "\n--- MENJALANKAN FILE SERVER (HARDENED) ---")
    print(Fore.CYAN + f"📁 Folder upload: {UPLOAD_FOLDER}")
    print(Fore.CYAN + f"📦 Maks upload: 20 MB")
    print(Fore.CYAN + f"✅ Extension diizinkan: {len(ALLOWED_EXT)} tipe")
    print(Fore.CYAN + f"🔒 Rate limit: {RATE_MAX_UPLOAD} upload/menit/IP")
    print(f"\nMemulai Flask (Port {PORT})...")
    t_flask = threading.Thread(target=run_flask, daemon=True)
    t_flask.start()
    time.sleep(2)

    print(f"Memulai Serveo Tunnel (subdomain: {SERVEO_SUBDOMAIN})...")
    print(Fore.CYAN + "Menunggu URL publik dari Serveo...\n")

    SERVEO_STATE["status"] = "pending"
    SERVEO_STATE["url"] = None

    cmd = [
        "ssh",
        "-o", "ServerAliveInterval=60",
        "-o", "ServerAliveCountMax=3",
        "-o", "ExitOnForwardFailure=yes",
        "-o", "StrictHostKeyChecking=no",
        "-R", f"{SERVEO_SUBDOMAIN}:80:localhost:{PORT}",
        "serveo.net"
    ]

    process = None
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )

        for line in process.stdout:
            line = line.rstrip()
            if not line:
                continue
            print(Fore.WHITE + "[serveo] " + line)
            _append_serveo_log(line)

            if SERVEO_STATE["url"] is None:
                match = re.search(
                    r'https?://[a-zA-Z0-9\-]+\.serveo(?:usercontent)?\.(?:net|com)',
                    line
                )
                if match:
                    SERVEO_STATE["url"] = match.group(0)
                    SERVEO_STATE["status"] = "online"
                    print(Fore.GREEN + "\n========================================")
                    print(Fore.GREEN + "ALAMAT WEB PUBLIK BERHASIL DIBUAT!")
                    print(Fore.WHITE + "Akses link ini dari HP/PC lain:")
                    print(Fore.CYAN + SERVEO_STATE["url"])
                    print(Fore.GREEN + "========================================\n")

        process.wait()
        SERVEO_STATE["status"] = "offline"

    except KeyboardInterrupt:
        print(Fore.YELLOW + "\nMenutup Serveo Tunnel...")
        SERVEO_STATE["status"] = "offline"
        if process:
            try:
                process.terminate()
            except Exception:
                pass
    except FileNotFoundError:
        SERVEO_STATE["status"] = "offline"
        SERVEO_STATE["log"] = "ssh tidak ditemukan. Install: pkg install openssh"
        print(Fore.RED + "Error: 'ssh' tidak ditemukan. Install: pkg install openssh")
    except Exception as e:
        SERVEO_STATE["status"] = "offline"
        SERVEO_STATE["log"] = f"Error: {e}"
        print(Fore.RED + f"Error: {e}")


if __name__ == "__main__":
    start_web_server()
