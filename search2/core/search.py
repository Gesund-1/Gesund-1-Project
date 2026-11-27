"""
search.py
---------
Versi Final: Mendukung folder bank, subfolder, dan file path.txt.
"""

import math
import re
import os
from collections import Counter, defaultdict
from .query_parser import tokenize, detect_mode, expand_tokens, OPERATORS

try:
    from rapidfuzz import fuzz as rf_fuzz
    def fuzzy_ratio(a, b): return rf_fuzz.ratio(a, b) / 100.0
    HAS_RAPIDFUZZ = True
except ImportError:
    from difflib import SequenceMatcher
    def fuzzy_ratio(a, b): return SequenceMatcher(None, a, b).ratio()
    HAS_RAPIDFUZZ = False

class SearchIndex:
    def __init__(self):
        self.docs = {}
        self.postings = defaultdict(dict)
        self.df = Counter()
        self.avg_len = 0.0
        self.N = 0
        self.vocab = set()
        self.tag_index = defaultdict(set)
        self.folder_index = defaultdict(set)
        self.ext_index = defaultdict(set)
        self.all_tags = set()
        self.base_folder = ""

    def build_from_raw_index(self, raw_index, base_folder=""):
        self.docs.clear(); self.postings.clear(); self.df.clear(); self.vocab.clear()
        self.tag_index.clear(); self.folder_index.clear(); self.ext_index.clear(); self.all_tags.clear()
        self.base_folder = os.path.abspath(base_folder) if base_folder else ""

        for doc_id, (path, meta) in enumerate(raw_index.items()):
            text = meta.get("text", "")
            ext = meta.get("ext", "").lower()
            tags = meta.get("auto_tags") or meta.get("tags") or []

            if self.base_folder:
                try: rel = os.path.relpath(path, self.base_folder)
                except ValueError: rel = os.path.basename(path)
            else: rel = os.path.basename(path)
            
            rel_dir = os.path.dirname(rel)
            folder_parts = [p for p in rel_dir.split(os.sep) if p]
            # Nama topik/folder ikut diindeks agar query "anekdot" menemukan
            # docs/bahasa-indonesia/anekdot/materi.txt meski kata itu tidak
            # berulang di isi materi.
            searchable_text = " ".join([text, *folder_parts, os.path.splitext(os.path.basename(path))[0]])
            tokens = tokenize(searchable_text, remove_stopwords=True)

            self.docs[doc_id] = {
                "path": path, "rel_path": rel, "folder_parts": folder_parts,
                "ext": ext, "text": text, "tokens": tokens,
                "tags": tags, "len": max(len(tokens), 1),
            }

            tf_counter = Counter(tokens)
            for term, tf in tf_counter.items():
                self.postings[term][doc_id] = tf
                self.vocab.add(term)
            for term in tf_counter.keys(): self.df[term] += 1
            for tag in tags:
                self.tag_index[tag].add(doc_id); self.all_tags.add(tag)
            for i in range(1, len(folder_parts) + 1):
                fp = "/".join(folder_parts[:i]); self.folder_index[fp].add(doc_id)
            if ext: self.ext_index[ext.lstrip(".")].add(doc_id)

        self.N = len(self.docs)
        total_len = sum(d["len"] for d in self.docs.values())
        self.avg_len = (total_len / self.N) if self.N else 0.0

    def list_tags(self): return sorted(self.all_tags)
    def list_folders(self): return sorted(self.folder_index.keys())
    def list_exts(self): return sorted(self.ext_index.keys())

    def correct_typo(self, token, min_ratio=0.75):
        if token in self.vocab or len(token) < 3: return token, False
        best_term, best_ratio = None, 0.0
        for term in self.vocab:
            if abs(len(term) - len(token)) > 2: continue
            ratio = fuzzy_ratio(token, term)
            if ratio > best_ratio: best_ratio = ratio; best_term = term
        if best_term and best_ratio >= min_ratio: return best_term, True
        return token, False

    def bm25(self, query_tokens, k1=1.5, b=0.75):
        scores = defaultdict(float)
        for term in query_tokens:
            if term not in self.postings: continue
            df = self.df[term]; idf = math.log(1.0 + (self.N - df + 0.5) / (df + 0.5))
            for doc_id, tf in self.postings[term].items():
                dl = self.docs[doc_id]["len"]; denom = tf + k1 * (1 - b + b * dl / (self.avg_len or 1))
                scores[doc_id] += idf * (tf * (k1 + 1)) / denom
        return dict(scores)

    def tfidf_cosine(self, query_tokens):
        if not query_tokens or self.N == 0: return {}
        def idf(term): return math.log((self.N + 1) / (self.df.get(term, 0) + 1)) + 1.0
        q_tf = Counter(query_tokens); q_vec = {t: q_tf[t] * idf(t) for t in q_tf}
        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
        candidates = set()
        for t in q_vec: candidates.update(self.postings.get(t, {}).keys())
        scores = {}
        for doc_id in candidates:
            doc_tf = Counter(self.docs[doc_id]["tokens"]); dot = doc_norm_sq = 0.0
            for t, q_weight in q_vec.items():
                d_tf = doc_tf.get(t, 0)
                if d_tf == 0: continue
                d_weight = d_tf * idf(t); dot += q_weight * d_weight; doc_norm_sq += d_weight * d_weight
            doc_norm = math.sqrt(doc_norm_sq) or 1.0
            scores[doc_id] = dot / (q_norm * doc_norm)
        return scores

    def fuzzy(self, query_tokens):
        if not query_tokens or not self.postings: return {}
        vocab = list(self.postings.keys()); scores = defaultdict(float)
        for q_tok in query_tokens:
            best = []
            for term in vocab:
                if abs(len(term) - len(q_tok)) > 3: continue
                r = fuzzy_ratio(q_tok, term)
                if r >= 0.80: best.append((term, r))
            best.sort(key=lambda x: -x[1])
            for term, ratio in best[:3]:
                for doc_id, tf in self.postings[term].items():
                    s = ratio * math.log(1 + tf)
                    if s > scores[doc_id]: scores[doc_id] = s
        return dict(scores)

def _normalize(scores):
    if not scores: return {}
    vals = list(scores.values()); mx, mn = max(vals), min(vals)
    if mx == mn: return {k: 1.0 for k in scores}
    return {k: (v - mn) / (mx - mn) for k, v in scores.items()}

EXT_BOOST = {".md": 1.10, ".txt": 1.08, ".json": 0.95, ".pdf": 1.00, ".docx": 1.00, ".doc": 1.00}

def _is_kata_kunci_line(stripped):
    low = stripped.lower()
    return (low.startswith("kata kunci") or low.startswith("keywords") or low.startswith("#tag"))

# ====================================================================
# FUNGSI SNIPPET
# ====================================================================
def make_snippet(text, tokens, exact_phrase=None, window=999999, max_lines=999999):
    if not text: return ""
    
    lines = text.splitlines()
    
    start_idx = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                start_idx = i + 1
                break

    valid_lines = lines[start_idx:]
    valid_lines = [ln for ln in valid_lines if not _is_kata_kunci_line(ln.strip())]
    
    return "\n".join(valid_lines)

def split_snippet(text, tokens, exact_phrase=None, window=999999, max_lines=999999, short_lines=6):
    full = make_snippet(text, tokens, exact_phrase, window, max_lines)
    if not full: return "", ""
    
    full_clean = full
    lines = full_clean.split("\n")
    
    if len(lines) <= short_lines: return full_clean, full_clean
    
    short = "\n".join(lines[:short_lines]).rstrip()
    if not short.endswith("…") and not short.endswith("..."): short += " …"
    return short, full_clean

def _apply_tag_filter(cands, tags, idx):
    if not tags: return cands
    res = set(cands)
    for t in tags:
        match = set()
        for tag in idx.all_tags:
            if tag == t or tag.startswith(t) or t in tag: match |= idx.tag_index[tag]
        res &= match
    return res

def _apply_folder_filter(cands, folders, idx):
    if not folders: return cands
    res = set(cands)
    for f in folders:
        match = set()
        for fp in idx.folder_index:
            if fp == f or fp.endswith("/" + f) or f in fp.split("/"): match |= idx.folder_index[fp]
        res &= match
    return res

def _apply_ext_filter(cands, exts, idx):
    if not exts: return cands
    match = set()
    for e in exts: match |= idx.ext_index.get(e.lower().lstrip("."), set())
    return set(cands) & match

def _apply_file_filter(cands, files, idx):
    if not files: return cands
    res = set(cands)
    for f in files:
        match = set()
        for d in cands:
            if f.lower() in os.path.basename(idx.docs[d]["path"]).lower(): match.add(d)
        res &= match
    return res

def _apply_exclude(cands, excl, idx):
    if not excl: return cands
    res = set(cands)
    for tok in excl:
        bad = set()
        for d in list(res):
            if re.search(r"\b" + re.escape(tok) + r"\b", idx.docs[d]["text"].lower()): bad.add(d)
        res -= bad
    return res

# ====================================================================
# KODE RAHASIA (path.txt)
# ====================================================================
def load_secret_codes(base_dir="."):
    codes = {}
    candidates = [os.path.join(base_dir, "path.txt"),
                  os.path.join(os.path.dirname(os.path.abspath(base_dir)), "path.txt")]
    path = next((candidate for candidate in candidates if os.path.isfile(candidate)), None)
    if path:
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    if "=" in line:
                        k, v = line.split("=", 1)
                        codes[k.strip().lower()] = v.strip().lower()
        except Exception:
            pass
    return codes

# ====================================================================
# SEARCH UTAMA
# ====================================================================

def search(query, index, top_n=999999, threshold=0.15, use_expansion=True, folder_filter=None, auto_correct=True):
    query_clean = query.strip().lower()
    if query_clean.startswith("∆daftar materi "):
        subject = re.sub(r"[^a-z0-9_-]", "", query_clean[len("∆daftar materi "):].strip())
        wanted_paths = {f"docs/{subject}/daftar.html", f"{subject}/daftar.html"}
        for doc_id, doc in index.docs.items():
            rel_path = doc.get("rel_path", "").replace("\\\\", "/").lower()
            if rel_path in wanted_paths:
                text = doc.get("text", "")
                short_snip, full_snip = split_snippet(text, [], None)
                return ([{
                    "score": 1.0, "title": f"Daftar Materi {subject.replace('-', ' ').title()}",
                    "path": doc["path"], "rel_path": doc["rel_path"],
                    "folder_parts": doc["folder_parts"], "ext": doc["ext"],
                    "tags": doc.get("tags", []), "snippet_short": short_snip,
                    "snippet_full": full_snip, "snippet": full_snip, "mode": "daftar"
                }], [subject], {}, {"mode": "daftar"})
        return [], [subject], {}, {"mode": "daftar"}
    if index.N == 0: return [], [], {}, {}

    # --- CEK KODE RAHASIA ---
    secret_codes = load_secret_codes(index.base_folder or ".")
    query_clean = query.strip().lower()
    
    if query_clean in secret_codes:
        target_file = secret_codes[query_clean]
        if not target_file.endswith((".txt", ".md", ".html", ".htm", ".pdf", ".docx", ".json")):
            target_file += ".html"
            
        results = []
        for doc_id, doc in index.docs.items():
            if "bank" not in doc["folder_parts"]:
                continue

            rel_path = doc["rel_path"].lower()
            filename = os.path.basename(doc["path"]).lower()
            
            if rel_path.endswith(target_file) or filename == target_file:
                raw_lines = doc["text"].splitlines()
                first_content_idx = 0
                title = filename
                for i, ln in enumerate(raw_lines):
                    if ln.strip():
                        title = ln.strip()
                        first_content_idx = i + 1
                        break
                
                content_only = "\n".join(raw_lines[first_content_idx:])
                short_snip, full_snip = split_snippet(content_only, [], None)
                
                results.append({
                    "score": 1.0,
                    "title": title,
                    "path": doc["path"], "rel_path": doc["rel_path"], "folder_parts": doc["folder_parts"],
                    "ext": doc["ext"], "tags": doc.get("tags", []), "snippet_short": short_snip,
                    "snippet_full": full_snip, "snippet": full_snip, "mode": "secret",
                })
                break
        return results, [query], {}, {}

    # --- PENCARIAN MAPEL ---
    # Query yang sama persis dengan nama folder mapel (contoh: "bahasa Indonesia")
    # menampilkan seluruh dokumen di bawah mapel tersebut, bukan hanya dokumen
    # yang kebetulan memuat kata "bahasa" atau "Indonesia" di isi materinya.
    def _subject_slug(value):
        value = value.casefold().strip()
        value = re.sub(r"[^\w\s-]", " ", value, flags=re.UNICODE)
        value = re.sub(r"[\s_-]+", "-", value).strip("-")
        return value

    subject_query = _subject_slug(query_clean)
    subject_roots = set()
    for doc in index.docs.values():
        parts = [p for p in doc.get("folder_parts", []) if p.lower() != "docs"]
        if parts and parts[0].lower() != "bank":
            subject_roots.add(parts[0].lower())

    matched_subject = next((root for root in subject_roots
                            if _subject_slug(root) == subject_query), None)

    # --- PENCARIAN BIASA ---
    parsed = detect_mode(query)
    mode = parsed["mode"]; tokens = parsed["tokens"]; ops = parsed["operators"]; exclude = parsed["exclude"]; exact_phrase = parsed["exact_phrase"]

    corrections, corrected_tokens = {}, []
    if auto_correct and tokens:
        for tok in tokens:
            fixed, changed = index.correct_typo(tok)
            if changed: corrections[tok] = fixed
            corrected_tokens.append(fixed)
    else: corrected_tokens = list(tokens)

    if matched_subject:
        candidates = {
            doc_id for doc_id, doc in index.docs.items()
            if (
                (lambda parts: bool(parts) and parts[0].lower() == matched_subject)(
                    [p for p in doc.get("folder_parts", []) if p.lower() != "docs"]
                )
                and os.path.basename(doc.get("path", "")).lower() not in {"daftar.html", "daftar.txt"}
            )
        }
        scores = {doc_id: 1.0 for doc_id in candidates}
        mode = "subject"
        # Jangan menyorot kata mapel di setiap snippet; query ini adalah filter mapel.
        corrected_tokens = []
    elif not corrected_tokens and (any(ops.values()) or exclude):
        candidates = set(index.docs.keys()); scores = {d: 1.0 for d in candidates}
    else:
        q_tokens = expand_tokens(corrected_tokens) if use_expansion else corrected_tokens
        bm25_s = index.bm25(q_tokens); tfidf_s = index.tfidf_cosine(q_tokens); fuzzy_s = index.fuzzy(q_tokens)
        if len(bm25_s) < 3 and use_expansion:
            q_tokens2 = expand_tokens(q_tokens); bm25_s.update(index.bm25(q_tokens2)); tfidf_s.update(index.tfidf_cosine(q_tokens2))
        bm25_n, tfidf_n, fuzzy_n = _normalize(bm25_s), _normalize(tfidf_s), _normalize(fuzzy_s)
        all_docs = set(bm25_n) | set(tfidf_n) | set(fuzzy_n)
        scores = {}
        for d in all_docs:
            base = (0.7 * bm25_n.get(d, 0.0) + 0.2 * tfidf_n.get(d, 0.0) + 0.1 * fuzzy_n.get(d, 0.0))
            scores[d] = base * EXT_BOOST.get(index.docs[d]["ext"], 1.0)
        candidates = set(scores.keys())

    candidates = _apply_tag_filter(candidates, ops.get("tag", []), index)
    candidates = _apply_folder_filter(candidates, ops.get("folder", []), index)
    candidates = _apply_ext_filter(candidates, ops.get("ext", []), index)
    candidates = _apply_file_filter(candidates, ops.get("file", []), index)
    if folder_filter: candidates = _apply_folder_filter(candidates, [folder_filter], index)
    candidates = _apply_exclude(candidates, exclude, index)

    final_candidates = []
    for d in candidates:
        final_candidates.append((d, scores.get(d, 0.0)))

    ranked = sorted(final_candidates, key=lambda x: -x[1])
    results = []
    for doc_id, score in ranked:
        if corrected_tokens and score < threshold: continue
        
        doc = index.docs[doc_id]
        
        raw_lines = doc["text"].splitlines()
        start_idx = 0
        if raw_lines and raw_lines[0].strip() == "---":
            for i in range(1, len(raw_lines)):
                if raw_lines[i].strip() == "---":
                    start_idx = i + 1
                    break
        raw_lines = raw_lines[start_idx:]
        
        first_content_idx = 0
        title = os.path.basename(doc["path"])
        if os.path.basename(doc["path"]).lower() in ("materi.txt", "materi.html"):
            topic = os.path.basename(os.path.dirname(doc["path"]))
            title = topic.replace("-", " ").replace("_", " ").title()
            content_only = "\n".join(raw_lines)
        else:
            for i, ln in enumerate(raw_lines):
                if ln.strip():
                    title = ln.strip().lstrip("# ").strip()
                    first_content_idx = i + 1
                    break
            content_only = "\n".join(raw_lines[first_content_idx:])
        short_snip, full_snip = split_snippet(content_only, corrected_tokens, exact_phrase)
        
        folder_parts = doc.get("folder_parts", [])
        mapel_raw = ""
        for part in folder_parts:
            if part.lower() not in ("docs", "bank"):
                mapel_raw = part
                break
        if not mapel_raw and folder_parts:
            mapel_raw = folder_parts[-1]
            
        mapel = mapel_raw.replace("-", " ").title() if mapel_raw else "Umum"

        results.append({
            "score": round(score, 4),
            "title": title,
            "mapel": mapel,
            "path": doc["path"], "rel_path": doc["rel_path"], "folder_parts": doc["folder_parts"],
            "ext": doc["ext"], "tags": doc.get("tags", []), "snippet_short": short_snip,
            "snippet_full": full_snip, "snippet": full_snip, "mode": mode,
        })
        if len(results) >= top_n: break

    meta = {"tags": ops.get("tag", []), "folders": ops.get("folder", []), "exts": ops.get("ext", []), "files": ops.get("file", []), "exclude": exclude}
    return results, corrected_tokens, corrections, meta
