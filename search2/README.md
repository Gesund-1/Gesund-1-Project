# Lenternet Search

Mesin pencari dokumen lokal dengan antarmuka web dan CLI. Dirancang agar dapat dijalankan di Termux maupun Python desktop.

## Struktur proyek

```text
search2/
├── core/
│   ├── database/
│   │   ├── .keyword          # Cache indeks; dibuat/diperbarui otomatis
│   │   └── stopwords-id.txt  # Stopword Bahasa Indonesia
│   ├── app.py
│   ├── indexer.py
│   ├── query_parser.py
│   ├── search.py
│   └── render.py
├── docs/                     # Materi HTML, daftar materi, dan bank soal
├── log/
│   ├── error/                # Hanya berisi log jika terjadi error
│   └── rencent/              # Riwayat query dan IP pengakses
├── media/
│   ├── webm/                 # Video WebM
│   └── webp/                 # Gambar WebP
├── tema/                     # Aset tema
├── web/                      # Antarmuka dan stylesheet bersama
├── install.sh
├── requirements.txt
├── run.sh
└── main.py
```

## Instalasi di Termux

Buka Termux, masuk ke folder proyek, lalu jalankan:

```bash
bash install.sh
```

Script memasang Python (jika belum ada) dan paket dalam `requirements.txt`.

## Menjalankan aplikasi

Menu interaktif:

```bash
bash run.sh
```

Jalankan web server langsung:

```bash
python main.py --web --port 8080
```

Buka `http://localhost:8080` di browser.

Pencarian CLI:

```bash
python main.py anekdot
python main.py "∆daftar materi pemrograman"
```

Paksa membangun ulang indeks:

```bash
python main.py --index ./docs --reindex
```

## Index dan reindex otomatis

- Cache indeks berada di `core/database/.keyword`.
- Saat aplikasi mulai, indeks membaca cache dan memeriksa waktu perubahan serta ukuran file.
- Jika tidak ada perubahan, data teks yang sudah diindeks digunakan kembali; tidak perlu reindex manual.
- Jika ada file baru, diubah, atau dihapus saat server berjalan, watcher mendeteksi perubahan dan memperbarui indeks.
- Opsi `--reindex` atau menu **Index Dokumen** memaksa pemindaian ulang penuh.
- File materi yang didukung termasuk HTML, TXT, Markdown, JSON, PDF, DOCX, dan DOC (dukungan PDF/DOCX/DOC memerlukan dependensi atau utilitas terkait).

## Format materi HTML

Semua materi disimpan sebagai `materi.html`. File materi berisi struktur dan konten HTML saja; jangan menaruh CSS per materi. Tampilan disediakan terpusat oleh `web/material.css`.

Elemen yang dapat digunakan:
- Judul: `<h1>`, subjudul: `<h2>`, bagian: `<h3>`, subbagian: `<h4>`.
- Paragraf: `<p>`, daftar: `<ul>`, `<ol>`, `<li>`.
- Tabel: `<table>`, `<thead>`, `<tbody>`, `<tr>`, `<th>`, `<td>`.
- Kode: `<pre><code>...</code></pre>`.
- Gambar: `<img src="/media/webp/nama.webp" alt="...">`.
- Video: `<video controls><source src="/media/webm/nama.webm" type="video/webm"></video>`.

HTML materi disanitasi saat ditampilkan. Script, style inline, dan elemen berbahaya tidak dijalankan.

## Daftar materi

Setiap mapel memiliki `daftar.html` di folder mapel. Untuk membuka daftar tertentu dari kotak pencarian, gunakan prefix khusus:

```text
∆daftar materi informatika
∆daftar materi pemrograman
∆daftar materi ppkn
```

Prefix harus diikuti nama folder mapel. Query ini hanya membuka daftar materi mapel yang diminta.

## Bank soal

Bank soal berada di `docs/bank/soal/`. Setiap halaman latihan berisi 10 pilihan ganda, 5 soal uraian, kunci jawaban pilihan ganda, dan pedoman jawaban uraian. Contoh materi berada di `docs/bank/contoh/`.

## Fungsi menu `run.sh`

| Opsi | Fungsi |
|---|---|
| 1. Index Dokumen | Memaksa pemindaian dan pembangunan ulang cache indeks |
| 2. Cari Dokumen (CLI) | Melakukan pencarian dari terminal |
| 3. Jalankan Web Server (Lokal) | Menjalankan web server lokal; default port 8080 |
| 4. Jalankan Web + Serveo | Menjalankan server pada port 5000 dan mencoba membuat tunnel SSH Serveo |
| 5. Cek Status & Dependensi | Memeriksa Python, library opsional, cache, dan jumlah dokumen |
| 6. Hapus Index Cache | Menghapus `core/database/.keyword`; indeks dibuat lagi saat pencarian/server berikutnya |
| 7. Hapus Recent Log | Menghapus `log/rencent/search.log` yang berisi query dan IP pengakses |
| 0. Keluar | Menutup menu |

Catatan: opsi Serveo memerlukan koneksi internet dan OpenSSH. Jangan bagikan URL tunnel ke publik jika dokumen berisi informasi pribadi.

## Log

- `log/error/er-1.txt` dibuat hanya jika terjadi error yang dicatat aplikasi. Folder tetap kosong bila tidak ada error.
- `log/rencent/search.log` mencatat waktu, IP pengakses, query, dan jumlah hasil. Hapus melalui opsi 7 di `run.sh`.
- Log error tidak dihapus ketika recent log dibersihkan.

## Fitur

- Index rekursif dan cache berbasis waktu modifikasi serta ukuran file.
- Index otomatis saat startup dan watcher untuk perubahan file saat server berjalan.
- Pencarian BM25/TF-IDF, fuzzy matching, koreksi typo, dan perluasan sinonim.
- Filter tag, folder, ekstensi, nama file, serta pengecualian.
- Pencarian dokumen di `bank/contoh/` dan `bank/soal/` melalui query biasa.
- Pencarian kode rahasia tetap tersedia bila `path.txt` dikonfigurasi.
- Snippet dengan highlight, autocomplete, tema antarmuka, dan tampilan materi HTML.
- Materi dapat memakai tabel, gambar, video, dan blok kode tanpa CSS di setiap file.

## Referensi materi pemrograman

Materi HTML, CSS, dan JavaScript diperluas dengan topik pembelajaran umum seperti struktur dokumen, formulir, multimedia, selector, layout responsif, DOM, event, dan asynchronous JavaScript. Referensi belajar:
- [W3Schools HTML Tutorial](https://www.w3schools.com/html/)
- [W3Schools CSS Tutorial](https://www.w3schools.com/css/)
- [W3Schools JavaScript Tutorial](https://www.w3schools.com/js/)
