#!/usr/bin/env python3
import os, sys, json, argparse, html, threading, time, re, mimetypes
from urllib.parse import urlparse, parse_qs, quote
from .indexer import build_index, extract_text, CACHE_FILE_DEFAULT
from .search import SearchIndex, search

YELLOW, CYAN, GREEN, MAGENTA, BLUE = "\033[93m", "\033[96m", "\033[92m", "\033[95m", "\033[94m"
RED = "\033[91m"
BOLD, DIM, RESET = "\033[1m", "\033[2m", "\033[0m"
USE_COLOR = sys.stdout.isatty()

def color(text, code): return f"{code}{text}{RESET}" if USE_COLOR else text

def print_results(results, tokens):
    if not results:
        print(color("Tidak ada hasil yang cocok.", DIM))
        return
    for i, r in enumerate(results, 1):
        print(f"\n{color('─'*60, DIM)}")
        print(f"{color(f'[{i}]', BOLD)} {color(f'{r['score']:.4f}', YELLOW)}  {color(r.get('title', os.path.basename(r['path'])), CYAN)}")
        for line in r["snippet_full"].split("\n"):
            print(f"   {line}")
        print()

def _render_typo_html(corrections):
    if not corrections: return ""
    items = [f"<b>{html.escape(k)}</b> &rarr; <b>{html.escape(v)}</b>" for k, v in corrections.items()]
    return f'<div class="typo">Koreksi ejaan: {" , ".join(items)}</div>'

def _render_result_html(r, tokens):
    """Render preview snippets as compact semantic HTML, never raw source HTML."""
    short_raw = r.get("snippet_short") or r.get("snippet", "")
    title = r.get("title", os.path.basename(r.get("path", "Tanpa Judul")))
    mapel = r.get("mapel", "")
    rel_path = r.get("rel_path", "")

    token_pattern = re.compile("|".join(re.escape(t) for t in tokens if t), re.I) if tokens else None

    def inline(value):
        value = html.escape(value, quote=False)
        if token_pattern:
            value = token_pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", value)
        value = re.sub(r"`([^`]+)`", r"<code>\1</code>", value)
        value = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", value)
        value = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", value)
        return value

    def is_table_separator(line):
        return bool(re.fullmatch(r"\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?", line.strip()))

    lines = [line.rstrip() for line in str(short_raw).splitlines()]
    # Jangan tampilkan judul H1 dua kali jika sudah dipakai sebagai judul card.
    for index, candidate in enumerate(lines):
        candidate = candidate.strip()
        if not candidate:
            continue
        first_heading = re.match(r"^#{1,6}\s+(.+?)\s*#*$", candidate)
        if first_heading and first_heading.group(1).strip().casefold() == str(title).strip().casefold():
            lines.pop(index)
        break
    output = []
    paragraph = []
    list_kind = None
    in_code = False
    code_lines = []
    table_rows = []

    def flush_paragraph():
        nonlocal paragraph
        if paragraph:
            output.append('<p>' + inline(' '.join(part.strip() for part in paragraph)) + '</p>')
            paragraph = []

    def flush_list():
        nonlocal list_kind
        if list_kind:
            output.append(f'</{list_kind}>')
            list_kind = None

    def flush_table():
        nonlocal table_rows
        if table_rows:
            output.append('<div class="snippet-table-wrap"><table class="snippet-table"><tbody>')
            for row_index, cells in enumerate(table_rows):
                tag = 'th' if row_index == 0 else 'td'
                output.append('<tr>' + ''.join(f'<{tag}>{inline(cell)}</{tag}>' for cell in cells) + '</tr>')
            output.append('</tbody></table></div>')
            table_rows = []

    for raw_line in lines:
        line = raw_line.strip()
        if line.startswith('```'):
            flush_paragraph(); flush_list(); flush_table()
            if in_code:
                output.append('<pre><code>' + html.escape('\n'.join(code_lines)) + '</code></pre>')
                code_lines = []
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_lines.append(raw_line)
            continue
        if not line:
            flush_paragraph(); flush_list(); flush_table()
            continue

        heading = re.match(r'^(#{1,6})\s+(.+?)\s*#*$', line)
        if heading:
            flush_paragraph(); flush_list(); flush_table()
            level = min(len(heading.group(1)) + 1, 6)
            output.append(f'<div class="snippet-heading level-{level}">{inline(heading.group(2))}</div>')
            continue

        if '|' in line and line.count('|') >= 2:
            cells = [cell.strip() for cell in line.strip('|').split('|')]
            if is_table_separator(line):
                continue
            flush_paragraph(); flush_list()
            table_rows.append(cells)
            continue
        else:
            flush_table()

        if line.startswith('>'):
            flush_paragraph(); flush_list()
            output.append('<blockquote>' + inline(line.lstrip('> ')) + '</blockquote>')
            continue

        ordered = re.match(r'^\d+[.)]\s+(.+)$', line)
        unordered = re.match(r'^[-*+]\s+(.+)$', line)
        if ordered or unordered:
            flush_paragraph()
            wanted = 'ol' if ordered else 'ul'
            if list_kind != wanted:
                flush_list()
                output.append(f'<{wanted}>')
                list_kind = wanted
            output.append('<li>' + inline((ordered or unordered).group(1)) + '</li>')
            continue

        flush_list()
        paragraph.append(line)

    if in_code:
        output.append('<pre><code>' + html.escape('\n'.join(code_lines)) + '</code></pre>')
    flush_paragraph(); flush_list(); flush_table()

    mapel_html = f'<span class="mapel-label">{html.escape(mapel)}</span>' if mapel else ""
    safe_path = html.escape(rel_path, quote=True)
    score = html.escape(str(r.get('score', 0)))
    return f"""
    <article class="result" data-doc-path="{safe_path}" role="button" tabindex="0"
             onclick="openDocument(this.dataset.docPath)"
             onkeydown="if(event.key==='Enter'||event.key===' '){{event.preventDefault();openDocument(this.dataset.docPath)}}">
      <div class="result-title">{html.escape(title)}</div>
      <div class="snippet-box snippet-short">{''.join(output)}</div>
      <div class="result-footer"><span class="score">Relevansi: {score}</span>{mapel_html}</div>
    </article>
    """

def run_web_server(folder, host, port, top_n, threshold):
    from http.server import BaseHTTPRequestHandler, HTTPServer

    # app.py berada di core/, sedangkan docs/, web/, dan tema/ berada di root proyek.
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    docs_dir = os.path.realpath(folder)
    theme_dir = os.path.realpath(os.path.join(base_dir, "tema"))
    media_dir = os.path.realpath(os.path.join(base_dir, "media"))
    log_error_dir = os.path.join(base_dir, "log", "error")
    log_recent_dir = os.path.join(base_dir, "log", "rencent")
    os.makedirs(log_error_dir, exist_ok=True)
    os.makedirs(log_recent_dir, exist_ok=True)

    def write_error(message):
        try:
            os.makedirs(log_error_dir, exist_ok=True)
            path = os.path.join(log_error_dir, "er-1.txt")
            with open(path, "a", encoding="utf-8") as log_file:
                log_file.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}\\n")
        except OSError:
            pass

    def write_recent(ip, query, result_count):
        try:
            os.makedirs(log_recent_dir, exist_ok=True)
            path = os.path.join(log_recent_dir, "search.log")
            safe_query = str(query).replace("\\n", " ")[:500]
            with open(path, "a", encoding="utf-8") as log_file:
                log_file.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] ip={ip} query={safe_query!r} results={result_count}\\n")
        except OSError as exc:
            write_error(f"Gagal menulis recent log: {exc}")

    state = {"idx": None, "last_mtime": 0}
    
    def load_idx(force=False):
        t0 = time.time()
        raw = build_index(folder, force=force)
        idx = SearchIndex()
        idx.build_from_raw_index(raw, base_folder=base_dir)
        state["idx"] = idx
        state["last_mtime"] = time.time()
        print(color(f"[WATCHER] Index dimuat dalam {time.time()-t0:.2f}s ({idx.N} dokumen).", DIM))

    load_idx(force=False)

    def watcher():
        last_mtimes = {}
        for root, _, files in os.walk(folder):
            for f in files:
                fp = os.path.join(root, f)
                try:
                    st = os.stat(fp)
                    last_mtimes[fp] = (st.st_mtime, st.st_size)
                except OSError:
                    pass

        while True:
            time.sleep(2)
            changed = False
            current_files = set()
            for root, _, files in os.walk(folder):
                for f in files:
                    fp = os.path.join(root, f)
                    current_files.add(fp)
                    try:
                        st = os.stat(fp)
                        signature = (st.st_mtime, st.st_size)
                    except OSError:
                        continue
                    if fp not in last_mtimes or signature != last_mtimes[fp]:
                        changed = True
                        last_mtimes[fp] = signature
            
            for fp in list(last_mtimes.keys()):
                if fp not in current_files:
                    changed = True
                    del last_mtimes[fp]
            
            if changed:
                print(color("\n[WATCHER] Perubahan file di docs/ terdeteksi. Memuat ulang index...", YELLOW))
                load_idx()
                for root, _, files in os.walk(folder):
                    for f in files:
                        fp = os.path.join(root, f)
                        try:
                            st = os.stat(fp)
                            last_mtimes[fp] = (st.st_mtime, st.st_size)
                        except OSError:
                            pass

    threading.Thread(target=watcher, daemon=True).start()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args): pass

        def do_GET(self):
            parsed = urlparse(self.path)
            
            if parsed.path == "/view":
                rel_path = parse_qs(parsed.query).get("path", [""])[0]
                # rel_path dari index relatif terhadap root proyek (contoh: docs/bahasa-indonesia/anekdot/materi.txt).
                if rel_path.replace("\\", "/").startswith("docs/"):
                    rel_path = rel_path.replace("\\", "/")[5:]
                requested = os.path.realpath(os.path.join(docs_dir, rel_path))
                if not requested.startswith(docs_dir + os.sep) or not os.path.isfile(requested):
                    self.send_error(404, "Dokumen tidak ditemukan")
                    return
                try:
                    from .render import render_document, render_html_document
                    if requested.lower().endswith((".html", ".htm")):
                        with open(requested, "r", encoding="utf-8", errors="replace") as source_file:
                            source_html = source_file.read()
                        body = render_html_document(source_html, os.path.basename(requested)).encode("utf-8")
                    else:
                        source_text = extract_text(requested)
                        if not source_text.strip():
                            self.send_error(415, "Format dokumen tidak didukung atau teks tidak dapat diekstrak")
                            return
                        body = render_document(source_text, os.path.basename(requested)).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    self.wfile.write(body)
                except Exception as exc:
                    write_error(f"Gagal menampilkan {requested}: {type(exc).__name__}: {exc}")
                    self.send_error(500, f"Gagal menampilkan dokumen: {exc}")
                return

            if parsed.path == "/material.css":
                css_path = os.path.join(base_dir, "web", "material.css")
                try:
                    with open(css_path, "rb") as css_file:
                        body = css_file.read()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/css; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    self.wfile.write(body)
                except OSError as exc:
                    write_error(f"Gagal memuat material.css: {exc}")
                    self.send_error(404, "Stylesheet tidak ditemukan")
                return

            if parsed.path.startswith("/media/"):
                fullpath = os.path.realpath(os.path.join(base_dir, parsed.path.lstrip("/")))
                if fullpath.startswith(media_dir + os.sep) and os.path.isfile(fullpath):
                    try:
                        with open(fullpath, "rb") as media_file:
                            content = media_file.read()
                        self.send_response(200)
                        self.send_header("Content-Type", mimetypes.guess_type(fullpath)[0] or "application/octet-stream")
                        self.send_header("Content-Length", str(len(content)))
                        self.send_header("X-Content-Type-Options", "nosniff")
                        self.end_headers()
                        self.wfile.write(content)
                    except OSError as exc:
                        write_error(f"Gagal membaca media {fullpath}: {exc}")
                        self.send_error(500, "Gagal membaca media")
                else:
                    self.send_error(404, "Media tidak ditemukan")
                return

            if parsed.path.startswith("/tema/"):
                filepath = parsed.path.lstrip("/")
                fullpath = os.path.realpath(os.path.join(base_dir, filepath))
                if fullpath.startswith(theme_dir + os.sep) and os.path.isfile(fullpath):
                    try:
                        with open(fullpath, "rb") as f: content = f.read()
                        self.send_response(200)
                        if fullpath.endswith((".jpg", ".jpeg")): self.send_header("Content-Type", "image/jpeg")
                        elif fullpath.endswith(".png"): self.send_header("Content-Type", "image/png")
                        
                        self.send_header("Cache-Control", "public, max-age=31536000")
                        self.send_header("Expires", "Thu, 31 Dec 2037 23:55:55 GMT")
                        
                        self.send_header("Content-Length", str(len(content)))
                        self.end_headers()
                        self.wfile.write(content)
                        return
                    except Exception: pass
                self.send_error(404, "File not found")
                return

            qs = parse_qs(parsed.query)
            q = qs.get("q", [""])[0].strip()
            
            if parsed.path == "/suggest":
                idx = state["idx"]
                suggestions = []
                if q and len(q) >= 2:
                    q_lower = q.lower()
                    for doc in list(idx.docs.values()):
                        topic = os.path.basename(os.path.dirname(doc["path"]))
                        candidates = [topic.replace("-", " ").title()]
                        candidates.extend(ln.strip().lstrip("# ") for ln in doc["text"].splitlines() if ln.strip())
                        for phrase in candidates:
                            if phrase.lower().startswith(q_lower) and phrase not in suggestions:
                                suggestions.append(phrase)
                                if len(suggestions) >= 7: break
                        if len(suggestions) >= 7: break
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                try: self.wfile.write(json.dumps(suggestions).encode("utf-8"))
                except BrokenPipeError: pass
                return

            if q:
                x_forwarded = self.headers.get('X-Forwarded-For')
                client_ip = x_forwarded.split(',')[0].strip() if x_forwarded else self.client_address[0]
                now = time.strftime("%H:%M:%S")
                log_msg = f"[{now}] {color(client_ip, CYAN)} | {color(f'\"{q}\"', YELLOW)}"
            else:
                log_msg = None

            t0 = time.time()
            idx = state["idx"]
            idx.base_folder = base_dir
            
            if q:
                # UI menampilkan 10 hasil teratas seperti mesin pencari umum.
                results, corrected, corrections, meta = search(q, idx, top_n=min(max(top_n, 1), 10), threshold=threshold)
            else:
                results, corrected, corrections, meta = [], [], {}, {}
                
            elapsed = time.time() - t0

            if q:
                x_forwarded = self.headers.get("X-Forwarded-For")
                client_ip = x_forwarded.split(",")[0].strip() if x_forwarded else self.client_address[0]
                write_recent(client_ip, q, len(results))

            if log_msg:
                status = f"{color(str(len(results)), GREEN)} hasil" if results else f"{color('0', RED)} hasil"
                print(f"  {log_msg} -> {status} ({elapsed:.3f}s)")

            results_html = "".join(_render_result_html(r, corrected) for r in results)
            if q and not results:
                results_html = '<p style="color:#8b949e; text-align:center; padding: 40px;">Tidak ada hasil yang cocok.</p>'

            # Baca Template HTML eksternal
            try:
                with open(os.path.join(base_dir, "web", "index.html"), "r", encoding="utf-8") as f:
                    template = f.read()
            except Exception as e:
                write_error(f"Gagal memuat web/index.html: {type(e).__name__}: {e}")
                self.send_error(500, f"Gagal memuat index.html: {e}")
                return

            # Ganti Placeholder dengan data aktual
            page = template.replace("{{ query }}", html.escape(q))
            page = page.replace("{{ typo_html }}", _render_typo_html(corrections))
            page = page.replace("{{ total }}", str(idx.N))
            page = page.replace("{{ n_results }}", str(len(results)))
            page = page.replace("{{ elapsed }}", f"{elapsed:.3f}")
            page = page.replace("{{ results_html }}", results_html)

            body = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            
            try: self.wfile.write(body)
            except BrokenPipeError: pass

    try:
        server = HTTPServer((host, port), Handler)
    except OSError:
        print(color(f"[ERROR] Port {port} sudah dipakai.", YELLOW))
        return

    print(color(f"\nWeb UI  : http://{host}:{port}", BOLD))
    print(color(f"Watcher : Aktif memantau folder {folder}", DIM))
    print(color("Log Aktivitas User akan muncul di bawah ini:", BOLD))
    print(color("--------------------------------------------------", DIM))
    
    try: server.serve_forever()
    except KeyboardInterrupt:
        print("\n[WEB] Server dihentikan.")
        server.server_close()

def build_parser():
    p = argparse.ArgumentParser(description="LocalSearch Engine")
    p.add_argument("query", nargs="*", help="Query pencarian.")
    p.add_argument("--index", metavar="FOLDER", default="./docs", help="Folder dokumen.")
    p.add_argument("--reindex", action="store_true", help="Paksa rebuild index.")
    p.add_argument("--json", action="store_true", help="Output JSON.")
    p.add_argument("--web", action="store_true", help="Jalankan UI web.")
    p.add_argument("--port", type=int, default=8080, help="Port web.")
    p.add_argument("--top", type=int, default=999999, help="Maks hasil.")
    p.add_argument("--threshold", type=float, default=0.15, help="Ambang batas skor.")
    return p

def main():
    args = build_parser().parse_args()
    
    if args.web:
        run_web_server(args.index, "0.0.0.0", args.port, args.top, args.threshold)
        return

    idx = SearchIndex()
    idx.build_from_raw_index(build_index(args.index, force=args.reindex), base_folder=args.index)
    
    query = " ".join(args.query).strip()
    if not query:
        print("Gunakan: python main.py [query] atau python main.py --web")
        return

    results, corrected, corrections, meta = search(query, idx, top_n=args.top, threshold=args.threshold)
    if args.json: print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        if corrections: print(f"Koreksi: {', '.join(f'{k}->{v}' for k,v in corrections.items())}")
        print_results(results, corrected)

if __name__ == "__main__":
    main()
