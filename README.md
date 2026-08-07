# SiPinjam — Sistem Peminjaman Buku Digital

[![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python)](https://python.org)
[![Flask](https://img.shields.io/badge/Flask-2.3-green?logo=flask)](https://flask.palletsprojects.com)
[![SQLite](https://img.shields.io/badge/Database-SQLite-blue?logo=sqlite)](https://sqlite.org)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

> Proyek Mata Kuliah Keamanan Aplikasi Web  
> **Universitas Muhammadiyah Makassar — Fakultas Teknik, Program Studi Informatika**

---

## Deskripsi

**SiPinjam** adalah aplikasi web sistem peminjaman buku berbasis Python/Flask dengan fitur keamanan lengkap sesuai standar **OWASP Top 10** dan **STRIDE Threat Modeling**.

---

## Fitur Utama

| Fitur | Keterangan |
|---|---|
| Autentikasi | Login, Register, Logout dengan bcrypt hashing |
| Dua Peran | Administrator & Pengguna Biasa |
| Kelola Buku | CRUD lengkap dengan manajemen stok |
| Peminjaman | Ajukan, setujui, tolak, kembalikan buku |
| Profil | Edit profil & ganti password |
| Log Keamanan | Pencatatan semua aktivitas penting |
| CSRF Protection | Semua form POST dilindungi token CSRF |
| Role-Based Access | Setiap halaman dibatasi sesuai peran |

---

## Keamanan yang Diterapkan

- **A01 Broken Access Control** — Dekorator `admin_required`, pemeriksaan kepemilikan data
- **A02 Cryptographic Failures** — Password di-hash dengan `bcrypt` (bukan plaintext)
- **A03 Injection** — ORM SQLAlchemy (zero raw SQL), input validation
- **A04 Insecure Design** — Business logic validation (batas pinjaman, duplikat)
- **A07 Authentication Failures** — Session cookie HttpOnly + SameSite=Lax
- **A09 Security Logging** — Catat LOGIN_SUCCESS, LOGIN_FAILED, ACCESS_DENIED, dll.
- **CSRF** — Flask-WTF CSRFProtect di semua form
- **IDOR** — Filter `user_id` pada setiap query data pengguna
- **Open Redirect** — Validasi parameter `next=` hanya path lokal

---

## Teknologi

| Komponen | Teknologi |
|---|---|
| Backend | Python 3.11 + Flask 2.3 |
| Database | SQLite (development) / PostgreSQL (production) |
| ORM | Flask-SQLAlchemy 3.0 |
| Auth | Flask-Login + Flask-Bcrypt |
| CSRF | Flask-WTF |
| UI | Bootstrap 5 + Font Awesome 6 |
| Testing | pytest + pytest-html (140 test case) |
| Production | Gunicorn + Render.com |

---

## Instalasi Lokal

```bash
# 1. Clone repositori
git clone https://github.com/USERNAME/sipinjam.git
cd sipinjam

# 2. Buat virtual environment (opsional tapi disarankan)
python -m venv venv
venv\Scripts\activate      # Windows
source venv/bin/activate   # Linux/Mac

# 3. Install dependencies
pip install -r requirements.txt

# 4. Salin file konfigurasi
copy .env.example .env
# Edit .env dan isi SECRET_KEY dengan nilai acak yang panjang

# 5. Jalankan aplikasi
python run.py
```

Buka browser: **http://127.0.0.1:5000**

**Akun default:**
| Peran | Email | Password |
|---|---|---|
| Admin | `admin@sipinjam.com` | `Admin@123456` |
| User | Daftar baru via `/auth/register` | — |

---

## Konfigurasi Environment Variables

Salin `.env.example` menjadi `.env` dan isi:

```env
SECRET_KEY=your-very-long-random-secret-key-here
DATABASE_URL=sqlite:///library.db
ADMIN_EMAIL=admin@sipinjam.com
ADMIN_PASSWORD=Admin@123456
FLASK_ENV=development
FLASK_DEBUG=0
```

> **Penting:** Jangan commit file `.env` ke GitHub. File ini sudah ada di `.gitignore`.

---

## Menjalankan Test

```bash
# Semua test (140 test case)
python -m pytest tests/

# Dengan laporan HTML
python -m pytest tests/ --html=tests/laporan_test.html

# Test keamanan saja
python -m pytest tests/test_security.py -v

# Test autentikasi saja
python -m pytest tests/test_auth.py -v
```

---

## Struktur Proyek

```
sipinjam/
├── app/
│   ├── __init__.py          # App factory, extensions
│   ├── models.py            # Database models
│   ├── auth/routes.py       # Login, Register, Logout
│   ├── admin/routes.py      # CRUD Admin
│   ├── user/routes.py       # Fitur Pengguna
│   └── main/routes.py       # Beranda
├── templates/
│   ├── base.html
│   ├── admin/               # 8 halaman admin
│   ├── user/                # 4 halaman user
│   ├── auth/                # Login & Register
│   └── errors/              # 403, 404, 500
├── static/
│   ├── css/style.css
│   └── js/main.js
├── tests/
│   ├── conftest.py          # Fixtures
│   ├── test_auth.py         # 24 test
│   ├── test_admin.py        # 41 test
│   ├── test_user.py         # 23 test
│   └── test_security.py     # 52 test keamanan
├── .env.example
├── .gitignore
├── Procfile
├── render.yaml
├── requirements.txt
├── runtime.txt
└── run.py
```

---

## Deployment ke Render.com

1. Fork/Push repositori ini ke GitHub
2. Buka [render.com](https://render.com) → **New Web Service**
3. Connect repositori GitHub ini
4. Render otomatis membaca `render.yaml`
5. Tambahkan environment variables:
   - `SECRET_KEY` → nilai acak panjang
   - `ADMIN_PASSWORD` → password admin
6. Klik **Deploy**

---

## Lisensi

MIT License — bebas digunakan untuk keperluan pendidikan.

---

*Dibuat untuk Tugas Proyek Keamanan Aplikasi Web — Informatika UNISMUH Makassar 2026*
#
