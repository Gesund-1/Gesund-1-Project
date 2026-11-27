# Finance Manager

Aplikasi pencatatan keuangan lokal berbasis Flask, SQLite, HTML, CSS, dan JavaScript.

## Instalasi Termux

```bash
pkg update
pkg install python
pip install -r requirements.txt
python app.py
```

Buka `http://127.0.0.1:5000` dari browser perangkat.

## Prefix Chat

Prefix Chat hanya menerima format berikut:

- `-cash 10000 jajan` — pengeluaran cash.
- `+cash 10000 uang saku` — pemasukan cash.
- `-vault 10000 beli bakso` — penarikan dari vault/tabungan; saldo vault berkurang dan cash bertambah.
- `+vault 10000000 gaji` — setoran ke vault/tabungan; saldo cash berkurang dan vault bertambah.
- `+dept 10000000 pinjam bank` — pinjaman baru; utang dan saldo cash bertambah.
- `-dept100000 bayar pinjaman bank` — pembayaran utang; utang dan saldo cash berkurang.

Nominal wajib positif, maksimal Rp1 triliun, dan keterangan maksimal 160 karakter. Penarikan vault tidak boleh melebihi saldo vault. Setoran vault memerlukan saldo cash yang cukup. Pembayaran dept tidak boleh melebihi sisa utang atau saldo cash.

## Input manual

Menu **Catat Keuangan** memiliki form manual terpisah dari parser Chat. Form menerima tanggal/waktu, arah (+/-), jenis (cash/dept/vault), nominal, dan keterangan. Form manual menggunakan endpoint `/api/transactions/manual`, sehingga input terstruktur tidak bercampur dengan format prefix Chat.

## Catatan akuntansi

- Saldo cash = pemasukan cash - pengeluaran cash + pinjaman dept - setoran vault + penarikan vault - pembayaran dept.
- Saldo vault = setoran vault - penarikan vault.
- Sisa dept = pinjaman dept - pembayaran dept.

Pinjaman baru menambah cash sekaligus kewajiban utang. Pembayaran utang mengurangi cash dan kewajiban utang. Setoran vault memindahkan cash ke vault; penarikan vault memindahkan vault kembali ke cash.

## Log aktivitas

Menu **Log** menyimpan aktivitas tambah, edit, dan hapus transaksi, termasuk sumber input (Chat, Manual, atau Keuangan). Riwayat disimpan di tabel SQLite `activity_logs`.

## Tema

Tombol ikon SVG matahari/bulan di header mengganti tema Light dan Dark. Pilihan tema disimpan di localStorage browser.

## Analitik

Menu Analitik menyediakan tiga grafik garis dari transaksi SQLite:

- Arus kas: pemasukan dan pengeluaran.
- Vault/tabungan: setoran dan penarikan.
- Dept/utang: pinjaman baru dan pembayaran.

Periode harian menampilkan 14 hari terakhir, mingguan menampilkan 12 minggu terakhir (Senin–Minggu), dan bulanan menampilkan 12 bulan terakhir. Grafik menunjukkan nominal transaksi per periode, bukan saldo akumulatif. Endpoint data: `/api/analytics?period=daily|weekly|monthly`.

Database berada di `database/finance.db`. Cadangkan file ini sebelum memperbarui aplikasi. Migrasi membuat tabel `activity_logs` secara otomatis tanpa menghapus transaksi yang sudah ada.


## Struktur halaman versi 2

Navigasi utama dipisah menjadi **Dash**, **Chat**, **Catat**, **Tabel**, **Analitik**, **Log**, dan **Tools**. Chat dimulai dalam keadaan kosong tanpa pesan sambutan; balasan bot hanya muncul setelah pengguna mengirim perintah.

- **Catat**: formulir transaksi manual.
- **Tabel**: pencarian, filter, edit, hapus, dan ekspor Excel.
- **Log**: tampilan terminal untuk aktivitas tambah/edit/hapus beserta waktu, sumber, dan ID transaksi.
- **Tools**: konversi mata uang, harga spot logam mulia, dan harga bahan pokok.

## Sumber data Tools

- Kurs: Frankfurter API (`api.frankfurter.dev`), gratis tanpa API key. Ini adalah kurs referensi harian/berdasarkan publikasi sumber, bukan harga trading per detik.
- Logam mulia: Gold API (`api.gold-api.com`), harga spot real-time untuk emas (XAU), perak (XAG), platinum (XPT), dan palladium (XPD). Nilai IDR per gram merupakan estimasi dari harga USD per troy ounce dikalikan kurs USD/IDR dan dibagi 31,1034768.
- Bahan pokok: `harga-pangan.fly.dev`, agregator publik tidak resmi dari data PIHPS Bank Indonesia. Cakupan komoditas dan wilayah mengikuti ketersediaan API. Data bersifat harian, bukan real-time per detik. Atribusi dan disclaimer sumber ditampilkan di aplikasi.

Semua API eksternal diakses dari browser. Jika penyedia sedang tidak tersedia, aplikasi menampilkan status gagal dan tidak membuat harga sendiri. Nama provinsi dapat diubah pada form harga bahan pokok.
