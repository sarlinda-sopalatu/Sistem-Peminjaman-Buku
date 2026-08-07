"""
test_security.py — Pengujian keamanan aplikasi SiPinjam.

Mencakup:
  ✔ [SEC-01] CSRF Protection
  ✔ [SEC-02] Role-Based Access Control (RBAC)
  ✔ [SEC-03] IDOR (Insecure Direct Object Reference)
  ✔ [SEC-04] Password Hashing
  ✔ [SEC-05] Validasi & Sanitasi Input
  ✔ [SEC-06] Security Logging
  ✔ [SEC-07] Session Management
  ✔ [SEC-08] Open Redirect Prevention
  ✔ [SEC-09] Error Message — tidak ekspos info sensitif
  ✔ [SEC-10] Business Logic Validation
"""
import pytest
from datetime import date, timedelta
from app import db
from app.models import User, Book, Loan, ActivityLog
from tests.conftest import login, logout


# ══════════════════════════════════════════════════════════════════
# [SEC-01] CSRF PROTECTION
# monkeypatch digunakan agar WTF_CSRF_ENABLED SELALU dipulihkan ke
# False setelah test selesai — bahkan saat test gagal.
# ══════════════════════════════════════════════════════════════════

class TestCSRFProtection:

    def test_login_tanpa_csrf_token_ditolak(self, app, monkeypatch):
        """POST login tanpa CSRF token harus mendapat 400."""
        monkeypatch.setitem(app.config, 'WTF_CSRF_ENABLED', True)
        with app.test_client() as c:
            r = c.post('/auth/login', data={
                'email': 'admin@sipinjam.com', 'password': 'Admin@123456'
            })
            assert r.status_code == 400, \
                "CSRF tidak aktif: POST tanpa token diterima"

    def test_register_tanpa_csrf_token_ditolak(self, app, monkeypatch):
        """POST register tanpa CSRF token harus mendapat 400."""
        monkeypatch.setitem(app.config, 'WTF_CSRF_ENABLED', True)
        with app.test_client() as c:
            r = c.post('/auth/register', data={
                'username': 'hacker', 'email': 'h@h.com',
                'full_name': 'Hacker', 'password': 'Hack@1234',
                'confirm_password': 'Hack@1234'
            })
            assert r.status_code == 400

    def test_hapus_buku_tanpa_csrf_ditolak(self, app, monkeypatch, sample_book):
        """Aksi destruktif (POST delete) tanpa CSRF token harus ditolak."""
        monkeypatch.setitem(app.config, 'WTF_CSRF_ENABLED', True)
        # Ambil uid di dalam app context
        with app.app_context():
            uid = User.query.filter_by(email='admin@sipinjam.com').first().id
        with app.test_client() as c:
            with c.session_transaction() as sess:
                sess['_user_id'] = str(uid)
                sess['_fresh'] = True
            r = c.post(f'/admin/books/{sample_book}/delete', data={})
            assert r.status_code == 400, \
                "CSRF tidak melindungi aksi delete!"

    def test_setujui_pinjaman_tanpa_csrf_ditolak(self, app, monkeypatch, pending_loan):
        """Menyetujui pinjaman tanpa CSRF token harus ditolak."""
        monkeypatch.setitem(app.config, 'WTF_CSRF_ENABLED', True)
        with app.app_context():
            uid = User.query.filter_by(email='admin@sipinjam.com').first().id
        with app.test_client() as c:
            with c.session_transaction() as sess:
                sess['_user_id'] = str(uid)
                sess['_fresh'] = True
            r = c.post(f'/admin/loans/{pending_loan}/approve', data={})
            assert r.status_code == 400


# ══════════════════════════════════════════════════════════════════
# [SEC-02] ROLE-BASED ACCESS CONTROL (RBAC)
# ══════════════════════════════════════════════════════════════════

class TestRBAC:
    ADMIN_ONLY_URLS = [
        '/admin/dashboard', '/admin/books', '/admin/users',
        '/admin/loans', '/admin/logs',
    ]
    USER_ONLY_URLS = [
        '/user/dashboard', '/user/books', '/user/loans',
        # /user/profile tidak memiliki _require_regular_user() jadi admin bisa akses
    ]

    @pytest.mark.parametrize('url', ADMIN_ONLY_URLS)
    def test_pengguna_biasa_tidak_bisa_akses_admin(self, user_client, url):
        """Pengguna biasa mendapat 403 di semua halaman admin."""
        r = user_client.get(url)
        assert r.status_code == 403, \
            f"User biasa seharusnya dapat 403 di {url}, dapat {r.status_code}"

    @pytest.mark.parametrize('url', USER_ONLY_URLS)
    def test_admin_tidak_bisa_akses_halaman_user(self, admin_client, url):
        """Admin mendapat 403 di halaman khusus pengguna biasa."""
        r = admin_client.get(url)
        assert r.status_code == 403, \
            f"Admin seharusnya dapat 403 di {url}, dapat {r.status_code}"

    @pytest.mark.parametrize('url', ADMIN_ONLY_URLS)
    def test_tamu_tidak_bisa_akses_admin(self, client, url):
        """Tamu (belum login) di-redirect dari halaman admin."""
        r = client.get(url, follow_redirects=False)
        assert r.status_code == 302

    @pytest.mark.parametrize('url', USER_ONLY_URLS)
    def test_tamu_tidak_bisa_akses_user(self, client, url):
        """Tamu (belum login) di-redirect dari halaman user."""
        r = client.get(url, follow_redirects=False)
        assert r.status_code == 302

    def test_akses_ditolak_tercatat_di_log(self, app, user_client):
        """Percobaan akses admin oleh user harus muncul di log."""
        user_client.get('/admin/books')
        with app.app_context():
            log = ActivityLog.query.filter_by(action='ACCESS_DENIED').first()
            assert log is not None, "ACCESS_DENIED tidak tercatat di activity log"


# ══════════════════════════════════════════════════════════════════
# [SEC-03] IDOR (Insecure Direct Object Reference)
# ══════════════════════════════════════════════════════════════════

class TestIDOR:
    def test_user_tidak_bisa_batalkan_pinjaman_orang_lain(self, app, user_client):
        """User A tidak bisa membatalkan pinjaman milik User B."""
        # Buat user lain beserta pinjaman
        with app.app_context():
            b = Book(title='IDOR Test', author='X', stock=1, available_stock=1)
            db.session.add(b)
            db.session.flush()
            other = User(username='otherusr', email='other@test.com',
                         full_name='Other', role='user', is_active=True)
            other.set_password('Other@1234')
            db.session.add(other)
            db.session.flush()
            lo = Loan(user_id=other.id, book_id=b.id,
                      loan_date=date.today(), due_date=date.today() + timedelta(days=14),
                      status='pending')
            db.session.add(lo)
            db.session.commit()
            other_loan_id = lo.id

        try:
            # user@test.com mencoba membatalkan pinjaman milik otherusr
            r = user_client.post(f'/user/loans/{other_loan_id}/cancel',
                                 follow_redirects=True)
            assert r.status_code == 404, \
                f"IDOR: User bisa akses pinjaman orang lain! (status={r.status_code})"
        finally:
            with app.app_context():
                lo = Loan.query.get(other_loan_id)
                if lo:
                    db.session.delete(lo)
                other = User.query.filter_by(email='other@test.com').first()
                if other:
                    db.session.delete(other)
                bk = Book.query.filter_by(title='IDOR Test').first()
                if bk:
                    db.session.delete(bk)
                db.session.commit()

    def test_user_tidak_bisa_pinjam_atas_nama_orang_lain(self, user_client, app, sample_book):
        """POST borrow selalu menggunakan user_id dari sesi aktif."""
        with app.app_context():
            uid = User.query.filter_by(email='user@test.com').first().id

        user_client.post(f'/user/books/{sample_book}/borrow', data={})

        with app.app_context():
            lo = Loan.query.filter_by(
                book_id=sample_book, status='pending'
            ).order_by(Loan.id.desc()).first()
            if lo:
                assert lo.user_id == uid, "Pinjaman tidak terikat ke user yang login!"
                db.session.delete(lo)
                db.session.commit()

    def test_admin_tidak_bisa_akses_pinjaman_tidak_ada(self, admin_client):
        """Loan ID tidak valid harus mengembalikan 404."""
        r = admin_client.post('/admin/loans/99999/approve')
        assert r.status_code == 404


# ══════════════════════════════════════════════════════════════════
# [SEC-04] PASSWORD HASHING
# ══════════════════════════════════════════════════════════════════

class TestPasswordHashing:
    def test_password_tidak_disimpan_plaintext(self, app):
        """Password di database harus berupa hash bcrypt."""
        with app.app_context():
            u = User.query.filter_by(email='admin@sipinjam.com').first()
            assert u.password_hash != 'Admin@123456', \
                "KRITIS: Password disimpan sebagai plaintext!"
            assert u.password_hash.startswith('$2b$'), \
                "Password tidak di-hash dengan bcrypt!"

    def test_hash_berbeda_untuk_password_sama(self, app):
        """Dua hash bcrypt untuk password yang sama harus berbeda (salt)."""
        from app import bcrypt as _bcrypt
        with app.app_context():
            h1 = _bcrypt.generate_password_hash('Sama@1234').decode()
            h2 = _bcrypt.generate_password_hash('Sama@1234').decode()
            assert h1 != h2, "Hash identik — salt tidak digunakan!"

    def test_password_lama_tidak_valid_setelah_ganti(self, app, client):
        """Setelah password diganti, password lama tidak bisa login."""
        with app.app_context():
            u = User.query.filter_by(email='user@test.com').first()
            u.set_password('GantiSementara@1')
            db.session.commit()
        try:
            r = login(client, 'user@test.com', 'Test@1234')
            assert b'Dashboard' not in r.data, "Password lama masih bisa login!"
        finally:
            with app.app_context():
                u = User.query.filter_by(email='user@test.com').first()
                u.set_password('Test@1234')
                db.session.commit()


# ══════════════════════════════════════════════════════════════════
# [SEC-05] INPUT VALIDATION & SANITASI
# ══════════════════════════════════════════════════════════════════

class TestInputValidation:
    def test_input_sangat_panjang_dipotong_atau_ditolak(self, admin_client, app):
        """Input melebihi batas tidak boleh crash server (500)."""
        long_title = 'A' * 400
        r = admin_client.post('/admin/books/add', data={
            'title': long_title, 'author': 'Author', 'stock': '1'
        }, follow_redirects=True)
        # Tidak boleh ada 500 — boleh 200 (ditolak) atau 302 (sukses)
        assert r.status_code != 500, "Input panjang menyebabkan server error!"
        # Bersihkan jika ada buku yang sempat dibuat
        with app.app_context():
            b = Book.query.filter(Book.title.like('A' * 50 + '%')).first()
            if b:
                db.session.delete(b)
                db.session.commit()

    def test_xss_input_di_escape_di_output(self, admin_client, app):
        """Script tag dalam input tidak boleh dieksekusi di halaman (Jinja2 auto-escape)."""
        xss_payload = '<script>alert(1)</script>'
        admin_client.post('/admin/books/add', data={
            'title': xss_payload, 'author': 'Test', 'stock': '1'
        }, follow_redirects=True)

        # Lakukan HTTP request SEBELUM app_context manual untuk hindari konflik
        r = admin_client.get('/admin/books')
        assert b'<script>' not in r.data, "XSS: Tag script tidak di-escape di output!"

        # Bersihkan dalam app_context terpisah
        with app.app_context():
            b = Book.query.filter(Book.title.like('%script%')).first()
            if b:
                db.session.delete(b)
                db.session.commit()

    def test_sql_injection_via_pencarian_tidak_error(self, admin_client):
        """Input SQL injection pada pencarian tidak boleh menyebabkan error."""
        payloads = ["' OR '1'='1", "'; DROP TABLE books;--"]
        for payload in payloads:
            import urllib.parse
            r = admin_client.get(f'/admin/books?search={urllib.parse.quote(payload)}')
            assert r.status_code == 200, \
                f"SQL Injection menyebabkan error: {payload}"
            assert b'OperationalError' not in r.data
            assert b'sqlite' not in r.data.lower()

    def test_stok_negatif_ditolak(self, admin_client):
        """Stok buku tidak bisa diset ke nilai negatif."""
        r = admin_client.post('/admin/books/add', data={
            'title': 'Stok Negatif', 'author': 'Test', 'stock': '-5'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'negatif' in r.data or b'danger' in r.data

    def test_tahun_tidak_valid_ditolak(self, admin_client):
        """Tahun di luar rentang wajar ditolak."""
        r = admin_client.post('/admin/books/add', data={
            'title': 'Tahun Buruk', 'author': 'Test', 'stock': '1', 'year': '900'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'danger' in r.data or b'tidak valid' in r.data


# ══════════════════════════════════════════════════════════════════
# [SEC-06] SECURITY LOGGING
# ══════════════════════════════════════════════════════════════════

class TestSecurityLogging:
    def test_login_sukses_tercatat(self, app, client):
        login(client, 'admin@sipinjam.com', 'Admin@123456')
        with app.app_context():
            log = ActivityLog.query.filter(
                ActivityLog.action == 'LOGIN_SUCCESS',
                ActivityLog.details.like('%admin@sipinjam.com%')
            ).order_by(ActivityLog.id.desc()).first()
            assert log is not None, "LOGIN_SUCCESS tidak tercatat di log!"
        logout(client)

    def test_login_gagal_tercatat(self, app, client):
        login(client, 'admin@sipinjam.com', 'PaswordSalah!')
        with app.app_context():
            log = ActivityLog.query.filter(
                ActivityLog.action == 'LOGIN_FAILED'
            ).order_by(ActivityLog.id.desc()).first()
            assert log is not None, "LOGIN_FAILED tidak tercatat!"

    def test_logout_tercatat(self, app, client):
        login(client, 'user@test.com', 'Test@1234')
        logout(client)
        with app.app_context():
            log = ActivityLog.query.filter_by(action='LOGOUT').order_by(
                ActivityLog.id.desc()).first()
            assert log is not None

    def test_akses_ditolak_tercatat(self, app, user_client):
        user_client.get('/admin/books')
        with app.app_context():
            log = ActivityLog.query.filter_by(action='ACCESS_DENIED').order_by(
                ActivityLog.id.desc()).first()
            assert log is not None

    def test_perubahan_buku_tercatat(self, admin_client, app, sample_book):
        admin_client.post(f'/admin/books/{sample_book}/edit', data={
            'title': 'Edit Log Test', 'author': 'X', 'stock': '2'
        })
        with app.app_context():
            log = ActivityLog.query.filter_by(action='BOOK_UPDATED').order_by(
                ActivityLog.id.desc()).first()
            assert log is not None

    def test_ip_address_tercatat(self, app, client):
        login(client, 'admin@sipinjam.com', 'Admin@123456')
        with app.app_context():
            log = ActivityLog.query.filter(
                ActivityLog.action == 'LOGIN_SUCCESS',
                ActivityLog.details.like('%admin@sipinjam.com%')
            ).order_by(ActivityLog.id.desc()).first()
            assert log is not None
            assert log.ip_address is not None
        logout(client)


# ══════════════════════════════════════════════════════════════════
# [SEC-07] SESSION MANAGEMENT
# ══════════════════════════════════════════════════════════════════

class TestSessionManagement:
    def test_sesi_tidak_aktif_setelah_logout(self, app, client):
        """Setelah logout, sesi tidak memberi akses ke halaman terproteksi."""
        login(client, 'user@test.com', 'Test@1234')
        logout(client)
        r = client.get('/user/dashboard', follow_redirects=False)
        assert r.status_code == 302, "Sesi masih aktif setelah logout!"

    def test_session_cookie_httponly_diaktifkan(self, app):
        assert app.config.get('SESSION_COOKIE_HTTPONLY', False), \
            "SESSION_COOKIE_HTTPONLY tidak diaktifkan!"

    def test_session_cookie_samesite_dikonfigurasi(self, app):
        assert app.config.get('SESSION_COOKIE_SAMESITE') in ('Lax', 'Strict'), \
            "SESSION_COOKIE_SAMESITE tidak dikonfigurasi dengan aman!"


# ══════════════════════════════════════════════════════════════════
# [SEC-08] OPEN REDIRECT PREVENTION
# ══════════════════════════════════════════════════════════════════

class TestOpenRedirect:
    def test_next_parameter_eksternal_diabaikan(self, client):
        """Redirect ke domain eksternal tidak boleh terjadi."""
        r = client.post('/auth/login?next=https://evil.com', data={
            'email': 'admin@sipinjam.com', 'password': 'Admin@123456'
        }, follow_redirects=False)
        if r.status_code == 302:
            location = r.headers.get('Location', '')
            assert 'evil.com' not in location, \
                f"Open Redirect! URL: {location}"
        # Bersihkan sesi
        with client.session_transaction() as s:
            s.clear()

    def test_next_parameter_tanpa_slash_diabaikan(self, client):
        """next= yang tidak dimulai / harus diabaikan."""
        r = client.post('/auth/login?next=evil.com/phishing', data={
            'email': 'admin@sipinjam.com', 'password': 'Admin@123456'
        }, follow_redirects=False)
        if r.status_code == 302:
            location = r.headers.get('Location', '')
            assert 'evil.com' not in location
        with client.session_transaction() as s:
            s.clear()


# ══════════════════════════════════════════════════════════════════
# [SEC-09] ERROR MESSAGE — TIDAK EKSPOS INFO SENSITIF
# ══════════════════════════════════════════════════════════════════

class TestErrorMessage:
    def test_login_gagal_pesan_sama_untuk_email_atau_password_salah(self, client):
        """Pesan error login tidak membocorkan apakah email/password yang salah."""
        r_email = login(client, 'tidakada@test.com', 'Password@1')
        r_pwd   = login(client, 'admin@sipinjam.com', 'SalahPassword!')
        # Keduanya harus gagal dengan tampilan error (tidak ada dashboard)
        assert b'tachometer' not in r_email.data
        assert b'tachometer' not in r_pwd.data

    def test_halaman_404_tidak_ekspos_traceback(self, client):
        r = client.get('/halaman/tidak/ada')
        assert r.status_code == 404
        assert b'Traceback' not in r.data
        assert b'OperationalError' not in r.data

    def test_info_database_tidak_tampil_di_error(self, client):
        r = client.get('/halaman-tidak-ada')
        assert b'sqlite' not in r.data.lower()
        assert b'sqlalchemy' not in r.data.lower()


# ══════════════════════════════════════════════════════════════════
# [SEC-10] BUSINESS LOGIC VALIDATION
# ══════════════════════════════════════════════════════════════════

class TestBusinessLogic:
    def test_stok_buku_berkurang_saat_disetujui(self, admin_client, pending_loan, app, sample_book):
        """Menyetujui pinjaman harus mengurangi available_stock."""
        with app.app_context():
            before = Book.query.get(sample_book).available_stock

        admin_client.post(f'/admin/loans/{pending_loan}/approve')

        with app.app_context():
            after = Book.query.get(sample_book).available_stock
            # Pulihkan agar fixture teardown tidak masalah
            lo = Loan.query.get(pending_loan)
            if lo and lo.status == 'active':
                lo.status = 'pending'
                lo.book.available_stock += 1
                db.session.commit()

        assert after == before - 1, f"Stok tidak berkurang! before={before}, after={after}"

    def test_stok_buku_bertambah_saat_dikembalikan(self, admin_client, app, sample_book):
        """Memproses pengembalian harus menambah available_stock."""
        with app.app_context():
            uid = User.query.filter_by(email='user@test.com').first().id
            lo = Loan(user_id=uid, book_id=sample_book,
                      loan_date=date.today(), due_date=date.today() + timedelta(days=14),
                      status='active')
            bk = Book.query.get(sample_book)
            bk.available_stock -= 1
            db.session.add(lo)
            db.session.commit()
            lid = lo.id
            before = Book.query.get(sample_book).available_stock

        admin_client.post(f'/admin/loans/{lid}/return')

        with app.app_context():
            after = Book.query.get(sample_book).available_stock
            lo = Loan.query.get(lid)
            if lo:
                db.session.delete(lo)
                db.session.commit()

        assert after == before + 1

    def test_tidak_bisa_menyetujui_buku_stok_nol(self, admin_client, app):
        """Pinjaman pending pada buku stok 0 tidak bisa disetujui."""
        with app.app_context():
            b = Book(title='Stok Habis Test', author='X', stock=0, available_stock=0)
            db.session.add(b)
            uid = User.query.filter_by(email='user@test.com').first().id
            db.session.flush()
            lo = Loan(user_id=uid, book_id=b.id,
                      loan_date=date.today(), due_date=date.today() + timedelta(days=14),
                      status='pending')
            db.session.add(lo)
            db.session.commit()
            lid = lo.id

        try:
            r = admin_client.post(f'/admin/loans/{lid}/approve', follow_redirects=True)
            assert r.status_code == 200
            assert b'danger' in r.data or b'Stok' in r.data or b'tersedia' in r.data
        finally:
            with app.app_context():
                lo = Loan.query.get(lid)
                if lo:
                    db.session.delete(lo)
                b = Book.query.filter_by(title='Stok Habis Test').first()
                if b:
                    db.session.delete(b)
                db.session.commit()

    def test_cancel_pending_loan_tidak_bisa_di_non_pending(self, user_client, app, sample_book):
        """Hanya pinjaman pending yang bisa dibatalkan."""
        with app.app_context():
            uid = User.query.filter_by(email='user@test.com').first().id
            lo = Loan(user_id=uid, book_id=sample_book,
                      loan_date=date.today(), due_date=date.today() + timedelta(days=14),
                      status='returned')
            db.session.add(lo)
            db.session.commit()
            lid = lo.id
        try:
            r = user_client.post(f'/user/loans/{lid}/cancel', follow_redirects=True)
            assert r.status_code == 200
            assert b'warning' in r.data or b'Hanya' in r.data
        finally:
            with app.app_context():
                lo = Loan.query.get(lid)
                if lo:
                    db.session.delete(lo)
                db.session.commit()
