import os
import tempfile
import unittest
from pathlib import Path

from core.indexer import build_index
from core.search import SearchIndex, search
from core.render import render_html_document


class HtmlStructureTests(unittest.TestCase):
    def test_html_is_indexed_and_bank_is_searchable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bahasa-indonesia" / "anekdot").mkdir(parents=True)
            (root / "bank" / "contoh").mkdir(parents=True)
            (root / "bahasa-indonesia" / "anekdot" / "materi.html").write_text(
                "<h1>Anekdot</h1><p>Humor dan kritik sosial.</p>", encoding="utf-8")
            (root / "bank" / "contoh" / "contoh-anekdot.html").write_text(
                "<h1>Contoh Anekdot</h1><p>Cerita humor anekdot.</p>", encoding="utf-8")
            cache = root / "cache" / ".keyword"
            raw = build_index(str(root), cache_path=str(cache))
            idx = SearchIndex()
            idx.build_from_raw_index(raw, base_folder=str(root))
            results = search("anekdot", idx, top_n=20)[0]
            paths = [item["rel_path"] for item in results]
            self.assertIn("bank/contoh/contoh-anekdot.html", paths)

    def test_subject_query_returns_all_documents_in_that_subject(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bahasa-indonesia" / "anekdot").mkdir(parents=True)
            (root / "bahasa-indonesia" / "puisi").mkdir(parents=True)
            (root / "bahasa-inggris" / "grammar").mkdir(parents=True)
            (root / "bank" / "soal").mkdir(parents=True)
            (root / "bahasa-indonesia" / "anekdot" / "materi.html").write_text(
                "<h1>Anekdot</h1><p>Kritik sosial dan humor.</p>", encoding="utf-8")
            (root / "bahasa-indonesia" / "puisi" / "materi.html").write_text(
                "<h1>Puisi</h1><p>Diksi dan majas.</p>", encoding="utf-8")
            (root / "bahasa-inggris" / "grammar" / "materi.html").write_text(
                "<h1>Grammar</h1><p>English sentence structure.</p>", encoding="utf-8")
            (root / "bank" / "soal" / "soal-bahasa-indonesia.html").write_text(
                "<h1>Soal Bahasa Indonesia</h1><p>Latihan.</p>", encoding="utf-8")
            raw = build_index(str(root), cache_path=str(root / ".keyword"))
            idx = SearchIndex()
            idx.build_from_raw_index(raw, base_folder=str(root))
            results = search("bahasa Indonesia", idx, top_n=20)[0]
            paths = {item["rel_path"] for item in results}
            self.assertEqual(paths, {
                "bahasa-indonesia/anekdot/materi.html",
                "bahasa-indonesia/puisi/materi.html",
            })
            self.assertTrue(all(item["mode"] == "subject" for item in results))

    def test_daftar_prefix_targets_only_subject_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pemrograman").mkdir()
            (root / "pemrograman" / "daftar.html").write_text(
                "<h1>Daftar Materi Pemrograman</h1><p>HTML CSS JavaScript</p>", encoding="utf-8")
            raw = build_index(str(root), cache_path=str(root / ".keyword"))
            idx = SearchIndex()
            idx.build_from_raw_index(raw, base_folder=str(root))
            results = search("∆daftar materi pemrograman", idx)[0]
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["rel_path"], "pemrograman/daftar.html")

    def test_html_renderer_removes_scripts_and_uses_shared_css(self):
        rendered = render_html_document(
            "<h1>Materi</h1><script>alert(1)</script><table><tr><td>Isi</td></tr></table>")
        self.assertIn("/material.css", rendered)
        self.assertIn("<table>", rendered)
        self.assertNotIn("<script", rendered)


if __name__ == "__main__":
    unittest.main()
