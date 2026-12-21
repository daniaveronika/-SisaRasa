# SisaRasa Analytics

Aplikasi dengan tiga role: Pengguna, Kasir, dan Penjual.

## Arsitektur pada source ini

- Backend: satu aplikasi FastAPI (`backend/pengguna/main.py`) untuk API ketiga role.
- Database: PostgreSQL melalui Supabase (`psycopg`).
- Frontend Pengguna: React + Vite di `frontend/pengguna`.
- Frontend Kasir: HTML/CSS/JavaScript di `frontend/kasir`, disajikan oleh FastAPI.
- Frontend Penjual: HTML/CSS/JavaScript di `frontend/penjual`, disajikan oleh FastAPI.
- Prediksi produksi: modul Python `backend/penjual/ml_model.py`.

Catatan: source ini tidak memakai server Node.js terpisah untuk Kasir/Penjual dan tidak memiliki folder `backend/penjual/ml-service` yang disebut di dokumentasi lama.

## Menjalankan backend lokal

Gunakan Python 3.10+.

```bash
python -m venv .venv
```

Aktifkan virtual environment, kemudian:

```bash
pip install -r backend/pengguna/requirements.txt
```

Salin `.env.example` menjadi `.env`, lalu isi:
- `DATABASE_URL`: connection string PostgreSQL/Supabase.
- `SISARASA_SECRET_KEY`: secret acak yang kuat dan hanya disimpan di environment server.
- `ALLOWED_ORIGINS`: origin frontend yang diizinkan, dipisahkan koma.

Jalankan dari folder utama proyek:

```bash
python -m uvicorn backend.pengguna.main:app --reload
```

API tersedia di `http://127.0.0.1:8000`.
Dokumentasi API tersedia di `/docs`.

## Frontend Pengguna

```bash
cd frontend/pengguna
npm ci
```

Buat `frontend/pengguna/.env` dengan:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000/api
```

Kemudian:

```bash
npm run dev
```

## Frontend Kasir dan Penjual

Keduanya disajikan oleh backend FastAPI pada origin yang sama:
- Kasir: `/login`, `/dashboard`, dan `/pages/...`
- Penjual: `/penjual/pages/dashboard.html`

Login dan hak akses ditentukan oleh role akun pada database.

## Deployment Render

Blueprint tersedia di `render.yaml`. Sebelum deploy:

1. Siapkan database PostgreSQL/Supabase dan seluruh tabel, constraint, index, serta data role yang dibutuhkan aplikasi.
2. Deploy service `sisarasa-api`.
3. Isi environment variable backend: `DATABASE_URL`, `SISARASA_SECRET_KEY`, dan `ALLOWED_ORIGINS`.
4. Deploy static site `sisarasa-pengguna`.
5. Isi `VITE_API_BASE_URL` pada static site dengan URL backend ditambah `/api`, misalnya `https://NAMA-API.onrender.com/api`.
6. Isi `ALLOWED_ORIGINS` pada backend dengan URL static site Pengguna yang sebenarnya.
7. Uji login dan alur transaksi untuk ketiga role setelah deploy.

Jangan memasukkan `.env` ke ZIP, Git, atau repositori publik. Gunakan environment variables pada platform hosting.

## Pemeriksaan yang tersedia

Pemeriksaan sintaks JavaScript:

```bash
npm run check:js
```

Pemeriksaan sintaks Python:

```bash
python -m compileall backend
```

Pemeriksaan sintaks tidak membuktikan koneksi database, kesesuaian skema SQL, maupun seluruh alur bisnis sudah benar.

## Keterbatasan yang masih perlu diselesaikan

- Source archive ini belum menyertakan migration/schema SQL lengkap untuk membuat database dari nol.
- Pembayaran pada sisi Pengguna masih simulasi, bukan integrasi payment gateway.
- Fallback demo di frontend Pengguna menggunakan localStorage dan tidak boleh dianggap sebagai autentikasi produksi.
- UI Kasir masih menawarkan pemulihan kata sandi, tetapi backend belum menyediakan endpoint forgot-password/reset-password.
- Prediksi produksi harus dievaluasi dengan data historis nyata sebelum dipakai sebagai dasar keputusan operasional.
