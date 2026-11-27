import os
import tempfile
import unittest

from core.indexer import build_index
from core.render import render_document
from core.app import _render_result_html


class IndexCacheRegressionTests(unittest.TestCase):
    def test_cache_rebuilds_when_size_changes_even_if_mtime_is_same(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            docs_dir = os.path.join(temp_dir, "docs")
            os.makedirs(docs_dir)
            document = os.path.join(docs_dir, "materi.txt")
            cache = os.path.join(temp_dir, "cache.json")

            with open(document, "w", encoding="utf-8") as file:
                file.write("materi awal")
            build_index(docs_dir, cache_path=cache, force=True)
            original_mtime = os.stat(document).st_mtime

            with open(document, "w", encoding="utf-8") as file:
                file.write("materi yang berubah")
            os.utime(document, (original_mtime, original_mtime))

            indexed = build_index(docs_dir, cache_path=cache)
            self.assertEqual(indexed[document]["text"], "materi yang berubah")


class DocumentRenderRegressionTests(unittest.TestCase):
    def test_inline_markdown_is_rendered(self):
        rendered = render_document("Teks **tebal**, *miring*, dan `kode`.")
        self.assertIn("<strong>tebal</strong>", rendered)
        self.assertIn("<em>miring</em>", rendered)
        self.assertIn("<code>kode</code>", rendered)

    def test_html_in_document_is_escaped(self):
        rendered = render_document("<script>alert('x')</script>")
        self.assertIn("&lt;script&gt;", rendered)
        self.assertNotIn("<script>", rendered)



class SearchSnippetMarkdownTests(unittest.TestCase):
    def test_heading_markers_are_not_shown_raw(self):
        rendered = _render_result_html({
            "snippet_short": "## Pengertian\n#### Ciri-ciri\nIsi **penting**",
            "title": "Contoh",
            "score": 1.0,
            "rel_path": "docs/contoh.txt",
        }, [])
        self.assertNotIn("## Pengertian", rendered)
        self.assertNotIn("#### Ciri-ciri", rendered)
        self.assertIn("snippet-heading", rendered)
        self.assertIn("<strong>penting</strong>", rendered)


if __name__ == "__main__":
    unittest.main()


class HtmlCardPreviewTests(unittest.TestCase):
    def test_card_preview_renders_semantic_blocks_and_escapes_text(self):
        rendered = _render_result_html({
            "snippet_short": """# Judul
Paragraf <script>alert(1)</script>.
- Poin satu
1. Poin dua
| Nama | Nilai |
|---|---|
| A | B |
```
print('aman')
```""",
            "title": "Materi <uji>", "score": 1.0,
            "rel_path": "docs/uji/materi.html",
        }, ["Poin"])
        self.assertIn('class="snippet-heading level-2"', rendered)
        self.assertIn("<ul>", rendered)
        self.assertIn("<ol>", rendered)
        self.assertIn('class="snippet-table"', rendered)
        self.assertIn("<pre><code>", rendered)
        self.assertIn("<mark>Poin</mark>", rendered)
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertIn("Materi &lt;uji&gt;", rendered)

    def test_html_extraction_preserves_heading_list_and_table_markers(self):
        import tempfile
        from pathlib import Path
        from core.indexer import extract_text
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "materi.html"
            path.write_text(
                "<main><h1>Judul</h1><p>Isi materi.</p>"
                "<ul><li>Satu</li><li>Dua</li></ul>"
                "<table><tr><th>Nama</th><th>Nilai</th></tr>"
                "<tr><td>A</td><td>B</td></tr></table></main>",
                encoding="utf-8")
            extracted = extract_text(str(path))
        self.assertIn("# Judul", extracted)
        self.assertIn("- Satu", extracted)
        self.assertIn("- Dua", extracted)
        self.assertIn("| Nama | Nilai |", extracted)


if __name__ == "__main__":
    unittest.main()
