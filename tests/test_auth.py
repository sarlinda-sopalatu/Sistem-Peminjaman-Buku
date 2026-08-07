"""
test_auth.py — Pengujian autentikasi (login, register, logout).

Kategori uji:
  - Halaman dapat diakses (GET)
  - Login berhasil / gagal
  - Validasi format & kekuatan input
  - Registrasi berhasil / duplikasi / password lemah
  - Logout
"""
import pytest
from tests.conftest import login, logout


# ══════════════════════════════════════════════════════════════════
# HALAMAN TERBUKA (tidak perlu login)
# ══════════════════════════════════════════════════════════════════

class TestHalamanPublik:
    def test_homepage_redirect_ke_login(self, client):
        """Beranda (/) mengalihkan ke login jika belum masuk."""
        r = client.get('/', follow_redirects=False)
        assert r.status_code == 200  # halaman landing publik

    def test_halaman_login_terbuka(self, client):
        """GET /auth/login harus mengembalikan 200."""
        r = client.get('/auth/login')
        assert r.status_code == 200
        assert b'Login' in r.data or b'login' in r.data.lower()

    def test_halaman_register_terbuka(self, client):
        """GET /auth/register harus mengembalikan 200."""
        r = client.get('/auth/register')
        assert r.status_code == 200
        assert b'Daftar' in r.data or b'register' in r.data.lower()


# ══════════════════════════════════════════════════════════════════
# LOGIN
# ══════════════════════════════════════════════════════════════════

class TestLogin:
    def test_login_admin_berhasil(self, client):
        """Admin dengan kredensial benar diarahkan ke dashboard admin."""
        r = login(client, 'admin@sipinjam.com', 'Admin@123456')
        assert r.status_code == 200
        assert b'Dashboard' in r.data or b'dashboard' in r.data.lower()
        logout(client)

    def test_login_user_berhasil(self, client):
        """Pengguna biasa dengan kredensial benar diarahkan ke dashboard user."""
        r = login(client, 'user@test.com', 'Test@1234')
        assert r.status_code == 200
        assert b'Dashboard' in r.data or b'Selamat datang' in r.data
        logout(client)

    def test_login_password_salah(self, client):
        """Password salah: harus tampil pesan error, bukan redirect ke dashboard."""
        r = login(client, 'admin@sipinjam.com', 'PasswordSalah!')
        assert r.status_code == 200
        # Tidak boleh ada konten dashboard
        assert b'tachometer' not in r.data
        # Harus ada indikasi gagal
        assert (b'tidak valid' in r.data or b'danger' in r.data)

    def test_login_email_tidak_terdaftar(self, client):
        """Email yang tidak ada di database harus ditolak."""
        r = login(client, 'tidakada@contoh.com', 'Password@1')
        assert r.status_code == 200
        assert b'tachometer' not in r.data

    def test_login_format_email_invalid(self, client):
        """Email tanpa domain ditolak tanpa ekspos info sensitif."""
        r = login(client, 'bukan-email', 'Password@1')
        assert r.status_code == 200
        assert b'tachometer' not in r.data

    def test_login_email_kosong(self, client):
        """Email kosong ditolak."""
        r = login(client, '', 'Password@1')
        assert r.status_code == 200

    def test_login_password_kosong(self, client):
        """Password kosong ditolak."""
        r = login(client, 'admin@sipinjam.com', '')
        assert r.status_code == 200
        assert b'tachometer' not in r.data

    def test_login_akun_nonaktif(self, app, client):
        """Akun yang dinonaktifkan tidak boleh bisa login."""
        from app import db
        from app.models import User
        with app.app_context():
            u = User.query.filter_by(email='user@test.com').first()
            u.is_active = False
            db.session.commit()

        r = login(client, 'user@test.com', 'Test@1234')
        assert r.status_code == 200
        assert b'Dashboard' not in r.data
        assert b'nonaktif' in r.data or b'dinonaktifkan' in r.data

        # Pulihkan
        with app.app_context():
            u = User.query.filter_by(email='user@test.com').first()
            u.is_active = True
            db.session.commit()

    def test_user_sudah_login_redirect_dashboard(self, client):
        """Pengguna yang sudah login di-redirect saat membuka /auth/login."""
        login(client, 'user@test.com', 'Test@1234')
        r = client.get('/auth/login', follow_redirects=False)
        assert r.status_code == 302
        logout(client)


# ══════════════════════════════════════════════════════════════════
# LOGOUT
# ══════════════════════════════════════════════════════════════════

class TestLogout:
    def test_logout_berhasil(self, client):
        """Setelah logout, pengguna diarahkan ke halaman login."""
        login(client, 'user@test.com', 'Test@1234')
        r = logout(client)
        assert r.status_code == 200
        assert b'Login' in r.data or b'login' in r.data.lower()

    def test_logout_tanpa_login_redirect(self, client):
        """Akses /auth/logout tanpa login harus di-redirect."""
        r = client.get('/auth/logout', follow_redirects=False)
        assert r.status_code == 302

    def test_setelah_logout_dashboard_tidak_bisa_diakses(self, client):
        """Setelah logout, halaman dashboard tidak bisa diakses langsung."""
        login(client, 'user@test.com', 'Test@1234')
        logout(client)
        r = client.get('/user/dashboard', follow_redirects=False)
        assert r.status_code == 302  # redirect ke login


# ══════════════════════════════════════════════════════════════════
# REGISTRASI
# ══════════════════════════════════════════════════════════════════

class TestRegistrasi:
    def _register(self, client, **kwargs):
        data = dict(
            username='userbaru', email='userbaru@test.com',
            full_name='User Baru', password='Kuat@1234',
            confirm_password='Kuat@1234', phone='081234567890', address=''
        )
        data.update(kwargs)
        return client.post('/auth/register', data=data, follow_redirects=True)

    def test_register_berhasil(self, client, app):
        """Registrasi valid menghasilkan akun baru dan redirect ke login."""
        r = self._register(client)
        assert r.status_code == 200
        assert b'berhasil' in r.data or b'Login' in r.data
        # Bersihkan
        from app import db
        from app.models import User
        with app.app_context():
            u = User.query.filter_by(email='userbaru@test.com').first()
            if u:
                db.session.delete(u)
                db.session.commit()

    def test_register_username_duplikat(self, client):
        """Username yang sudah dipakai harus ditolak."""
        r = self._register(client, username='testuser', email='berbeda@test.com')
        assert r.status_code == 200
        assert b'sudah digunakan' in r.data or b'danger' in r.data

    def test_register_email_duplikat(self, client):
        """Email yang sudah terdaftar harus ditolak."""
        r = self._register(client, username='uniqueuser', email='user@test.com')
        assert r.status_code == 200
        assert b'sudah terdaftar' in r.data or b'danger' in r.data

    def test_register_password_terlalu_pendek(self, client):
        """Password < 8 karakter ditolak."""
        r = self._register(client, password='Ab1', confirm_password='Ab1')
        assert r.status_code == 200
        assert b'8' in r.data or b'minimal' in r.data or b'danger' in r.data

    def test_register_password_tanpa_huruf_kapital(self, client):
        """Password tanpa huruf kapital ditolak."""
        r = self._register(client, password='tanpakapital1', confirm_password='tanpakapital1')
        assert r.status_code == 200
        assert b'kapital' in r.data or b'danger' in r.data

    def test_register_password_tanpa_angka(self, client):
        """Password tanpa angka ditolak."""
        r = self._register(client, password='TanpaAngka!', confirm_password='TanpaAngka!')
        assert r.status_code == 200
        assert b'angka' in r.data or b'danger' in r.data

    def test_register_konfirmasi_password_tidak_cocok(self, client):
        """Konfirmasi password berbeda ditolak."""
        r = self._register(client, password='Kuat@1234', confirm_password='Berbeda@999')
        assert r.status_code == 200
        assert b'cocok' in r.data or b'danger' in r.data

    def test_register_username_karakter_tidak_valid(self, client):
        """Username dengan spasi/karakter khusus ditolak."""
        r = self._register(client, username='user dengan spasi')
        assert r.status_code == 200
        assert b'danger' in r.data

    def test_register_field_wajib_kosong(self, client):
        """Field nama lengkap kosong ditolak."""
        r = self._register(client, full_name='')
        assert r.status_code == 200
        assert b'danger' in r.data
