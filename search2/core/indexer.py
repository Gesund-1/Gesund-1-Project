"""
indexer.py
----------
Scan folder + ekstraksi teks + AUTO-GENERATE TAG + Auto Encoding Detection.
"""

import os
import re
import json
import subprocess
from pathlib import Path
from collections import Counter

# Coba import detektor encoding
try:
    import charset_normalizer
    HAS_CHARSET_NORMALIZER = True
except ImportError:
    HAS_CHARSET_NORMALIZER = False
    try:
        import chardet
        HAS_CHARDET = True
    except ImportError:
        HAS_CHARDET = False

try:
    from pypdf import PdfReader
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False

try:
    from docx import Document
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False


SUPPORTED_EXT = {".txt", ".md", ".html", ".htm", ".json", ".pdf", ".docx", ".doc"}
CACHE_FILE_DEFAULT = str(Path(__file__).resolve().parent / "database" / ".keyword")
CACHE_VERSION = 4

TAG_STOPWORDS = {
    "yang", "dan", "di", "ke", "dari", "ini", "itu", "dengan", "untuk",
    "pada", "adalah", "akan", "atau", "juga", "sudah", "telah", "ada",
    "dalam", "oleh", "sebagai", "saja", "hanya", "bisa", "dapat",
    "the", "and", "or", "of", "to", "in", "on", "at", "for",
}

def _clean_tag(s):
    if not s: return ""
    s = s.strip().lower().lstrip("#")
    s = re.sub(r"[^\w\s-]", "", s)
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    return s if 2 <= len(s) <= 30 else ""

def _tags_from_filename(path):
    name = re.sub(r"^\d+[-_\s]+", "", Path(path).stem)
    return [t for p in re.split(r"[-_\s]+", name) if (t := _clean_tag(p)) and t not in TAG_STOPWORDS and len(t) >= 3]

def _tags_from_folder(path, base):
    if not base: return []
    try: rel = os.path.relpath(path, base)
    except ValueError: return []
    return [t for p in os.path.dirname(rel).split(os.sep) if (t := _clean_tag(p)) and t not in TAG_STOPWORDS]

def _tags_from_headings(text, max_tags=5):
    tags = []
    for line in text.splitlines()[:40]:
        s = line.strip()
        if not s or len(s) < 3: continue
        is_h, c = False, s
        if s.startswith("#"): c, is_h = s.lstrip("#").strip(), True
        elif s.isupper() and len(s) <= 80: is_h = True
        elif s.endswith(":") and len(s) <= 60: c, is_h = s.rstrip(":"), True
        if is_h:
            for w in re.split(r"[-_\s,;()]+", c):
                if (t := _clean_tag(w)) and t not in TAG_STOPWORDS and len(t) >= 4:
                    tags.append(t)
                    if len(tags) >= max_tags: return tags
    return tags

def _tags_from_frequency(text, max_tags=8, min_freq=3):
    words = re.findall(r"\b[a-zA-Z]{5,}\b", text.lower())
    counter = Counter(w for w in words if w not in TAG_STOPWORDS)
    return [w for w, c in counter.most_common(max_tags) if c >= min_freq]

def auto_generate_tags(path, text, base_folder=""):
    if not text: return []
    sources = [
        _tags_from_filename(path), _tags_from_folder(path, base_folder),
        _tags_from_headings(text), _tags_from_frequency(text),
    ]
    seen, res = set(), []
    for src in sources:
        for t in src:
            if t and t not in seen:
                seen.add(t); res.append(t)
    return res[:15]

# ====================================================================
# EKSTRAKTOR TEKS DENGAN AUTO ENCODING YANG LEBIH AKURAT
# ====================================================================
def _read_text_plain(path):
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except Exception:
        return ""

    # 1. Cek BOM (Byte Order Mark) untuk UTF-8/16/32
    if raw.startswith(b'\xff\xfe') or raw.startswith(b'\xfe\xff'):
        try: return raw.decode('utf-16')
        except: pass
    if raw.startswith(b'\xef\xbb\xbf'):
        try: return raw.decode('utf-8-sig')
        except: pass

    # 2. Coba UTF-8 murni terlebih dahulu
    # Ini menangkap ASCII dan semua simbol/emoji modern
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        pass

    # 3. Jika bukan UTF-8, gunakan detektor untuk legacy encodings (cp1252, latin-1, shift_jis, dll)
    enc = None
    if HAS_CHARSET_NORMALIZER:
        try:
            result = charset_normalizer.from_bytes(raw).best()
            if result: enc = result.encoding
        except Exception: pass
    elif HAS_CHARDET:
        try:
            enc = chardet.detect(raw).get("encoding")
        except Exception: pass

    # 4. Fallback decode
    if enc and enc.lower() not in ('utf-8', 'ascii'): # Jika terdeteksi utf-8 tapi error di langkah 2, abaikan
        try:
            return raw.decode(enc)
        except Exception:
            pass

    # 5. Pilihan terakhir (paksa baca agar tidak crash)
    return raw.decode("utf-8", errors="replace")

def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f: data = json.load(f)
    except Exception: return ""
    parts = []
    def _walk(obj, kp=""):
        if isinstance(obj, dict):
            for k, v in obj.items(): _walk(v, f"{kp} {k}".strip())
        elif isinstance(obj, list):
            for item in obj: _walk(item, kp)
        else: parts.append(f"{kp} {obj}".strip())
    _walk(data)
    return " ".join(parts)

def _read_pdf(path):
    if not HAS_PYPDF: return ""
    try:
        reader = PdfReader(path)
        return "\n".join(p.extract_text() or "" for p in reader.pages)
    except Exception: return ""

def _read_docx(path):
    if not HAS_DOCX: return ""
    try:
        doc = Document(path)
        return "\n".join([p.text for p in doc.paragraphs if p.text] + [c.text for tb in doc.tables for r in tb.rows for c in r.cells if c.text])
    except Exception: return ""

def _read_doc_old(path):
    for tool in ("antiword", "catdoc"):
        try:
            res = subprocess.run([tool, path], capture_output=True, text=True, timeout=15)
            if res.returncode == 0 and res.stdout.strip(): return res.stdout
        except Exception: pass
    return ""

def _read_html(path):
    """Ekstrak HTML menjadi teks berstruktur agar preview card tetap terbaca.

    Marker Markdown ringan dipakai hanya sebagai representasi teks indeks:
    heading, daftar, tabel, kutipan, dan blok kode tetap dapat dikenali renderer.
    """
    try:
        from bs4 import BeautifulSoup, NavigableString, Tag
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            soup = BeautifulSoup(f.read(), "html.parser")
        if soup.head:
            soup.head.decompose()
        for node in soup(["script", "style", "noscript", "template", "svg"]):
            node.decompose()

        root = soup.body or soup
        main = root.find("main", recursive=False)
        if main:
            root = main
        blocks = []

        def inline_text(node, skip_lists=False):
            parts = []
            for child in node.descendants:
                if isinstance(child, NavigableString):
                    if skip_lists:
                        ancestor = child.parent
                        nested_list_text = False
                        while ancestor is not None and ancestor is not node:
                            if getattr(ancestor, "name", None) in {"ul", "ol"}:
                                nested_list_text = True
                                break
                            ancestor = getattr(ancestor, "parent", None)
                        if nested_list_text:
                            continue
                    value = str(child).strip()
                    if value:
                        parts.append(value)
            return re.sub(r"\s+", " ", " ".join(parts)).strip()

        def walk(node):
            if isinstance(node, NavigableString):
                value = str(node).strip()
                if value:
                    blocks.append(value)
                return
            if not isinstance(node, Tag):
                return
            name = (node.name or "").lower()
            if name in {"script", "style", "noscript", "template", "svg"}:
                return
            if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
                value = inline_text(node)
                if value:
                    blocks.append("#" * int(name[1]) + " " + value)
                return
            if name == "p":
                value = inline_text(node)
                if value:
                    blocks.append(value)
                return
            if name in {"ul", "ol"}:
                ordered = name == "ol"
                direct_items = node.find_all("li", recursive=False)
                for number, item in enumerate(direct_items, 1):
                    value = inline_text(item, skip_lists=True)
                    if value:
                        marker = f"{number}. " if ordered else "- "
                        blocks.append(marker + value)
                    for nested in item.find_all(["ul", "ol"], recursive=False):
                        walk(nested)
                return
            if name == "li":
                value = inline_text(node, skip_lists=True)
                if value:
                    blocks.append("- " + value)
                for nested in node.find_all(["ul", "ol"], recursive=False):
                    walk(nested)
                return
            if name == "table":
                for row in node.find_all("tr"):
                    cells = row.find_all(["th", "td"], recursive=False)
                    values = [inline_text(cell) for cell in cells]
                    if any(values):
                        blocks.append("| " + " | ".join(values) + " |")
                return
            if name == "pre":
                value = node.get_text("\n", strip=True)
                if value:
                    blocks.extend(["```", value, "```"])
                return
            if name == "blockquote":
                value = inline_text(node)
                if value:
                    blocks.append("> " + value)
                return
            if name in {"br", "hr"}:
                blocks.append("")
                return
            if name == "img":
                alt = (node.get("alt") or "").strip()
                if alt:
                    blocks.append(alt)
                return
            if name in {"body", "main", "article", "section", "div", "header", "footer", "figure", "figcaption"}:
                for child in node.children:
                    walk(child)
                return
            # Elemen inline di luar paragraf: ambil teksnya tanpa markup.
            value = inline_text(node)
            if value:
                blocks.append(value)

        for child in root.children:
            walk(child)
        # Rapikan baris kosong beruntun tanpa menghapus pemisah antarblok.
        cleaned = []
        for block in blocks:
            block = block.strip()
            if block:
                cleaned.append(block)
            elif cleaned and cleaned[-1] != "":
                cleaned.append("")
        return "\n".join(cleaned).strip()
    except Exception:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return re.sub(r"<[^>]+>", " ", f.read())
        except OSError:
            return ""

def extract_text(path):
    ext = Path(path).suffix.lower()
    if ext in (".txt", ".md"): return _read_text_plain(path)
    if ext in (".html", ".htm"): return _read_html(path)
    if ext == ".json": return _read_json(path)
    if ext == ".pdf": return _read_pdf(path)
    if ext == ".docx": return _read_docx(path)
    if ext == ".doc": return _read_doc_old(path)
    return ""

def scan_folder(folder):
    docs = []
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder): return docs
    for root, _, files in os.walk(folder):
        for name in files:
            ext = Path(name).suffix.lower()
            if ext not in SUPPORTED_EXT: continue
            full = os.path.join(root, name)
            try: st = os.stat(full)
            except Exception: continue
            docs.append({"path": full, "mtime": st.st_mtime, "size": st.st_size, "ext": ext})
    return docs

def load_cache(path):
    if not os.path.isfile(path): return {}
    try:
        with open(path, "r", encoding="utf-8") as f: return json.load(f)
    except Exception: return {}

def save_cache(path, data):
    """Simpan cache secara atomik agar cache lama tidak rusak jika proses terhenti."""
    temp_path = path + ".tmp"
    try:
        cache_dir = os.path.dirname(os.path.abspath(path))
        os.makedirs(cache_dir, exist_ok=True)
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, path)
    except (OSError, TypeError, ValueError):
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except OSError:
            pass

def build_index(folder, cache_path=CACHE_FILE_DEFAULT, force=False):
    folder_abs = os.path.abspath(folder)
    cache = {} if force else load_cache(cache_path)
    scanned = scan_folder(folder)

    new_index, reused, extracted, skipped, total_tags = {}, 0, 0, 0, 0

    for doc in scanned:
        path, mtime = doc["path"], doc["mtime"]
        cached = cache.get(path)
        if (cached and cached.get("mtime") == mtime
                and cached.get("size") == doc["size"]
                and cached.get("_cache_version") == CACHE_VERSION
                and "auto_tags" in cached):
            new_index[path] = cached
            reused += 1
            total_tags += len(cached.get("auto_tags", []))
            continue

        text = extract_text(path)
        if not text.strip():
            skipped += 1
            continue

        tags = auto_generate_tags(path, text, base_folder=folder_abs)
        total_tags += len(tags)
        new_index[path] = {
            "text": text, "mtime": mtime, "size": doc["size"],
            "ext": doc["ext"], "auto_tags": tags,
            "_cache_version": CACHE_VERSION,
        }
        extracted += 1

    save_cache(cache_path, new_index)
    print(f"[INDEX] Total: {len(scanned)} | Cache: {reused} | Baru: {extracted} | Skip: {skipped} | Tag: {total_tags}")
    return new_index
