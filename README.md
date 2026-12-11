# SisaRasa Analytics

Aplikasi pencatatan transaksi kasir dan dashboard penjual untuk membantu UMKM memantau penjualan, produksi, sisa makanan, dan rekomendasi produksi hari berikutnya.

## Teknologi

- Frontend: HTML, CSS, JavaScript.
- Backend kasir: Node.js HTTP server dan penyimpanan transaksi JSON.
- Backend penjual: Node.js HTTP server dan API JSON.
- Machine learning: Python, FastAPI, scikit-learn, NumPy.

> Catatan: versi source ini memakai file JSON, bukan SQLite. File transaksi operasional dibuat saat aplikasi berjalan dan tidak disertakan dalam arsip.

## Prasyarat

- Node.js 18 atau lebih baru.
- Python 3.10 atau lebih baru.
- pip.

## Instalasi

Dari folder utama proyek:

```bash
python -m venv .venv
```

Aktifkan virtual environment, lalu pasang dependensi ML:

```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1
pip install -r backend/penjual/ml-service/requirements

# macOS/Linux
source .venv/bin/activate
pip install -r backend/penjual/ml-service/requirements
```

## Menjalankan aplikasi

Buka tiga terminal dari folder utama proyek.

**Terminal 1 — backend kasir**

```bash
npm run kasir
```

Kasir berjalan di `http://127.0.0.1:3101`.

**Terminal 2 — backend penjual**

```bash
npm run penjual
```

Penjual berjalan di `http://127.0.0.1:3102`.

**Terminal 3 — layanan machine learning**

```bash
npm run ml
```

ML berjalan di `http://127.0.0.1:8001`; pemeriksaan status tersedia di `/health`.

## Akun demo

| Aplikasi | Username | Password |
|---|---|---|
| Kasir | `kasir` | `Kasir123!` |
| Penjual | `tenant` | `Tenant123!` |

Ganti kredensial demo dan tambahkan mekanisme pengelolaan akun yang aman sebelum dipakai di lingkungan produksi. Akun penjual demo pada file JSON hanya untuk pengujian lokal.

## Integrasi kasir → penjual → ML

1. Kasir menyimpan checkout ke `backend/kasir/transaksi-data.json`.
2. Item transaksi menyimpan `id`, `tenantId`, `name`, `price`, `quantity`, dan `total`.
3. Backend penjual membaca file transaksi kasir yang sama, lalu menyaring item berdasarkan `tenantId` akun penjual.
4. Riwayat penjualan per produk dikirim ke layanan ML saat penjual meminta prediksi.
5. ML mengelompokkan unit terjual per tanggal. Jika tersedia setidaknya delapan hari kalender, Random Forest dilatih dari histori aktual tersebut; jika belum, sistem memakai weighted moving average dan menandai metode fallback.
6. Rekomendasi produksi adalah hasil forecast penjualan ditambah buffer 5%. Tanpa riwayat transaksi, sistem tidak mengarang angka dan mengembalikan rekomendasi nol.

## Pemeriksaan kode

Pemeriksaan sintaks JavaScript:

```bash
npm run check:js
```

Pemeriksaan Python:

```bash
python -m compileall backend/penjual/ml-service
```

## Catatan penting

- Kasir dan penjual harus dijalankan pada komputer yang sama karena integrasi saat ini membaca file transaksi JSON bersama. Jangan jalankan dua salinan proyek yang berbeda dan berharap datanya otomatis tersinkron.
- File JSON cocok untuk demo/prototipe lokal. Untuk penggunaan multi-user/produksi, pindahkan transaksi, akun, dan data produk ke database dengan transaksi atomik dan kontrol akses.
- ML membutuhkan histori transaksi harian. Hasil prediksi belum dapat dianggap akurat secara statistik sebelum tersedia data operasional yang cukup dan evaluasi pada data uji terpisah.


Login penjual telah diselaraskan secara visual dengan login kasir: layout dua kolom, panel identitas di kiri, form di kanan, latar gradasi hijau, aksen lime, dan responsif mobile. ID loginForm, username, password, loginError dipertahankan sehingga auth.js tetap berfungsi.
