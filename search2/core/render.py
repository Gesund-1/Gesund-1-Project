# Renderer dokumen HTML dengan sanitasi berlapis dan stylesheet terpusat.
import html
from urllib.parse import urlsplit

ALLOWED_TAGS = {
    "a", "abbr", "b", "blockquote", "br", "caption", "code", "col",
    "colgroup", "dd", "del", "div", "dl", "dt", "em", "figcaption",
    "figure", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "i", "img",
    "li", "main", "ol", "p", "pre", "s", "section", "small", "source",
    "span", "strong", "sub", "sup", "table", "tbody", "td", "tfoot",
    "th", "thead", "tr", "u", "ul", "video", "audio"
}
DROP_TAGS = {"script", "style", "iframe", "object", "embed", "form", "input",
             "button", "textarea", "select", "option", "link", "meta", "base"}
GLOBAL_ATTRS = {"class", "id", "title"}
TAG_ATTRS = {
    "a": {"href", "title", "target", "rel"},
    "img": {"src", "alt", "width", "height", "loading"},
    "video": {"src", "controls", "width", "height", "poster"},
    "audio": {"src", "controls"},
    "source": {"src", "type"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan", "scope"},
}
SAFE_PROTOCOLS = {"http", "https", "mailto"}


def _safe_url(value):
    value = str(value or "").strip()
    if not value:
        return value
    if value.startswith(("/", "./", "../", "#")):
        return value
    scheme = urlsplit(value).scheme.lower()
    if not scheme or scheme in SAFE_PROTOCOLS:
        return value
    return None


def _sanitize_with_bleach(fragment):
    import bleach
    attrs = {"*": list(GLOBAL_ATTRS)}
    attrs.update({tag: list(values) for tag, values in TAG_ATTRS.items()})
    return bleach.clean(fragment, tags=ALLOWED_TAGS, attributes=attrs,
                        protocols=SAFE_PROTOCOLS, strip=True)


def _sanitize_with_bs4(fragment):
    # Fallback sanitizer agar materi tetap dirender saat Bleach gagal.
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(fragment, "html.parser")
    for tag in list(soup.find_all(True)):
        name = (tag.name or "").lower()
        if name in DROP_TAGS:
            tag.decompose()
            continue
        if name not in ALLOWED_TAGS:
            tag.unwrap()
            continue
        permitted = GLOBAL_ATTRS | TAG_ATTRS.get(name, set())
        cleaned = {}
        for key, value in list(tag.attrs.items()):
            key = key.lower()
            if key not in permitted or key.startswith("on"):
                continue
            if isinstance(value, list):
                value = " ".join(str(part) for part in value)
            if key in {"href", "src", "poster"}:
                value = _safe_url(value)
                if value is None:
                    continue
            if key == "target" and value not in {"_blank", "_self"}:
                continue
            cleaned[key] = value
        tag.attrs = cleaned
    for link in soup.find_all("a", target="_blank"):
        rel = set(link.get("rel", []))
        rel.update({"noopener", "noreferrer"})
        link["rel"] = sorted(rel)
    return str(soup)


def _extract_fragment(source):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(source, "html.parser")
    body = soup.body or soup
    main = body.find("main", recursive=False)
    container = main if main else body
    return "".join(str(node) for node in container.contents)


def render_html_document(source: str, title: str = "Materi") -> str:
    # Sanitasi HTML dengan fallback aman jika Bleach tidak tersedia/kompatibel.
    try:
        fragment = _extract_fragment(source)
        try:
            clean = _sanitize_with_bleach(fragment)
        except Exception:
            clean = _sanitize_with_bs4(fragment)
    except Exception:
        clean = "<pre>" + html.escape(str(source)) + "</pre>"
    safe_title = html.escape(str(title), quote=True)
    return f'''<!doctype html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{safe_title}</title><link rel="stylesheet" href="/material.css"></head>
<body><main class="materi">{clean}</main></body></html>'''


def render_document(text: str, title: str = "Materi") -> str:
    # Render teks/Markdown lama menjadi HTML semantik.
    try:
        import mistune
        markdown = mistune.create_markdown(plugins=["table", "strikethrough"])
        fragment = markdown(text)
    except Exception:
        fragment = "<pre>" + html.escape(str(text)) + "</pre>"
    return render_html_document(fragment, title)
