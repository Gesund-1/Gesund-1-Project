"""
query_parser.py
---------------
Deteksi mode query + parsing search operators.
Operator: tag:, folder:, ext:, file:, re:
Exclude: -term
Exact: "..." atau "..."~N (proximity)
"""

import re
import os

STOPWORD_FILE = os.path.join(os.path.dirname(__file__), "database", "stopwords-id.txt")

FALLBACK_STOPWORDS = {
    "yang", "dan", "di", "ke", "dari", "ini", "itu", "dengan", "untuk",
    "pada", "adalah", "akan", "atau", "juga", "sudah", "telah", "ada",
    "apa", "siapa", "kapan", "dimana", "mengapa", "bagaimana", "berapa",
}

def load_stopwords(path=STOPWORD_FILE):
    try:
        with open(path, "r", encoding="utf-8") as f:
            words = {line.strip().lower() for line in f if line.strip()}
        return words if words else FALLBACK_STOPWORDS
    except Exception:
        return FALLBACK_STOPWORDS

STOPWORDS = load_stopwords()

QUESTION_WORDS = {
    "apa", "apakah", "apaan", "siapa", "siapakah", "kapan", "kapankah",
    "bilamana", "dimana", "mana", "kemana", "darimana",
    "mengapa", "kenapa", "mengapakah", "bagaimana", "bagaimanakah",
    "gimana", "berapa", "berapakah", "adakah", "bisakah", "bolehkah",
}

def normalize(text):
    return re.sub(r"\s+", " ", text.strip().lower())

def strip_punctuation(text):
    cleaned = re.sub(r"[^\w\s\"':-]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", cleaned).strip()

def tokenize(text, remove_stopwords=True):
    text = normalize(strip_punctuation(text))
    tokens = re.findall(r"\b[\w'-]+\b", text, flags=re.UNICODE)
    if remove_stopwords:
        tokens = [t for t in tokens if t not in STOPWORDS and len(t) > 1]
    return tokens

def detect_special_queries(query):
    """Deteksi exact phrase, proximity (~N), dan regex (re:)."""
    res = {"exact_phrase": None, "proximity": None, "regex": None}
    
    # 1. Cek Proximity: "kata1 kata2"~N
    prox_match = re.search(r'"([^"]+)"\s*~(\d+)', query)
    if prox_match:
        res["exact_phrase"] = prox_match.group(1).strip()
        res["proximity"] = int(prox_match.group(2))
        query = query.replace(prox_match.group(0), "")
    else:
        # 2. Cek Exact Phrase biasa: "kata1 kata2"
        exact_match = re.search(r'"([^"]+)"', query)
        if exact_match:
            res["exact_phrase"] = exact_match.group(1).strip()
            query = query.replace(exact_match.group(0), "")

    # 3. Cek Regex: re:pola
    re_match = re.search(r'\bre\s*:\s*([^\s]+)', query, re.IGNORECASE)
    if re_match:
        res["regex"] = re_match.group(1)
        query = query.replace(re_match.group(0), "")

    return query, res

def has_question_word(tokens):
    return any(tok in QUESTION_WORDS for tok in tokens)

OPERATORS = {"tag", "folder", "ext", "file"}

def parse_operators(query):
    operators = {op: [] for op in OPERATORS}
    exclude = []

    def _op_replace(m):
        key = m.group(1).lower()
        val = m.group(2).strip()
        if key in OPERATORS and val:
            operators[key].append(val.lower())
        return ""

    pattern_op = re.compile(r'\b(tag|folder|ext|file)\s*:\s*([^\s"\']+)', re.IGNORECASE)
    text = pattern_op.sub(_op_replace, query)

    def _ex_replace(m):
        exclude.append(m.group(1).lower())
        return ""

    text = re.sub(r'(?:^|\s)-(\w+)', _ex_replace, text)
    text = re.sub(r"\s+", " ", text).strip()

    return {"text": text, "operators": operators, "exclude": exclude}

def detect_mode(query):
    parsed_ops = parse_operators(query)
    clean_query = parsed_ops["text"]

    clean_query, special = detect_special_queries(clean_query)

    raw_tokens = tokenize(clean_query, remove_stopwords=False)
    tokens = tokenize(clean_query, remove_stopwords=True)

    question_type = None
    for tok in raw_tokens:
        if tok in QUESTION_WORDS:
            question_type = tok
            break

    has_ops = any(parsed_ops["operators"][k] for k in OPERATORS)

    if special["regex"]:
        mode = "regex"
    elif special["proximity"] is not None:
        mode = "proximity"
    elif special["exact_phrase"]:
        mode = "exact"
    elif has_ops and not raw_tokens:
        mode = "filter"
    elif has_question_word(raw_tokens) or "?" in query:
        mode = "adiksimba"
    elif len(raw_tokens) <= 3:
        mode = "keyword"
    else:
        mode = "kalimat"

    if not tokens:
        tokens = raw_tokens

    return {
        "mode": mode,
        "tokens": tokens,
        "raw_tokens": raw_tokens,
        "exact_phrase": special["exact_phrase"],
        "proximity": special["proximity"],
        "regex": special["regex"],
        "question_type": question_type,
        "operators": parsed_ops["operators"],
        "exclude": parsed_ops["exclude"],
    }

SYNONYMS = {
    "install":  ["pasang", "setup", "instalasi"],
    "pasang":   ["install", "setup"],
    "buat":     ["bikin", "membuat", "create"],
    "bikin":    ["buat", "membuat"],
    "hapus":    ["delete", "menghapus"],
    "cari":     ["search", "mencari", "temukan"],
    "presiden": ["kepala negara", "president"],
    "termux":   ["android terminal", "terminal android"],
    "file":     ["berkas", "dokumen"],
    "cara":     ["langkah", "tutorial"],
}

def expand_tokens(tokens):
    expanded = list(tokens)
    seen = set(tokens)
    for tok in tokens:
        for syn in SYNONYMS.get(tok, []):
            for s in tokenize(syn, remove_stopwords=False):
                if s not in seen:
                    seen.add(s)
                    expanded.append(s)
    return expanded
