"""
test_admin.py — Pengujian fitur administrator.

Kategori uji:
  - Halaman admin hanya bisa diakses admin
  - CRUD Buku
  - CRUD Pengguna
  - Manajemen Peminjaman (setujui, tolak, kembalikan)
  - Log aktivitas
"""
import pytest
from app import db
from app.models import User, Book, Loan
from tests.conftest import login, logout


# ══════════════════════════════════════════════════════════════════
# KONTROL AKSES ADMIN
# ══════════════════════════════════════════════════════════════════

class TestAksesAdmin:
    ADMIN_URLS = [
        '/admin/dashboard', '/admin/books', '/admin/users',
        '/admin/loans', '/admin/logs', '/admin/profile',
        '/admin/books/add', '/admin/users/add',
    ]

    def test_admin_dashboard_tersedia(self, admin_client):
        r = admin_client.get('/admin/dashboard')
        assert r.status_code == 200
        assert b'Dashboard' in r.data

    @pytest.mark.parametrize('url', ADMIN_URLS)
    def test_halaman_admin_perlu_login(self, client, url):
        """Semua halaman admin mengalihkan tamu ke login."""
        r = client.get(url, follow_redirects=False)
        assert r.status_code == 302

    def test_user_biasa_diblokir_dari_admin(self, user_client):
        """Pengguna biasa mendapat 403 saat akses halaman admin."""
        r = user_client.get('/admin/dashboard')
        assert r.status_code == 403

    def test_logs_akses_ditolak_tercatat(self, app, user_client):
        """Percobaan akses admin oleh user harus tercatat di log."""
        from app.models import ActivityLog
        user_client.get('/admin/dashboard')
        with app.app_context():
            log = ActivityLog.query.filter_by(action='ACCESS_DENIED').first()
            assert log is not None


# ══════════════════════════════════════════════════════════════════
# CRUD BUKU
# ══════════════════════════════════════════════════════════════════

class TestCRUDBuku:
    def test_daftar_buku_tampil(self, admin_client):
        r = admin_client.get('/admin/books')
        assert r.status_code == 200

    def test_form_tambah_buku_tampil(self, admin_client):
        r = admin_client.get('/admin/books/add')
        assert r.status_code == 200
        assert b'Tambah' in r.data

    def test_tambah_buku_berhasil(self, admin_client, app):
        r = admin_client.post('/admin/books/add', data={
            'title': 'Buku Admin Test', 'author': 'Penulis Test',
            'isbn': 'ISBN-ADM-001', 'publisher': 'Penerbit Test',
            'year': '2024', 'category': 'Testing', 'stock': '2',
            'description': 'Deskripsi buku test'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'berhasil' in r.data or b'Buku Admin Test' in r.data
        # Cleanup
        with app.app_context():
            b = Book.query.filter_by(isbn='ISBN-ADM-001').first()
            if b:
                db.session.delete(b)
                db.session.commit()

    def test_tambah_buku_judul_kosong_ditolak(self, admin_client):
        r = admin_client.post('/admin/books/add', data={
            'title': '', 'author': 'Penulis Test', 'stock': '1'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'danger' in r.data or b'harus diisi' in r.data

    def test_tambah_buku_isbn_duplikat_ditolak(self, admin_client, sample_book, app):
        with app.app_context():
            buku = Book.query.get(sample_book)
            isbn_existing = buku.isbn
        r = admin_client.post('/admin/books/add', data={
            'title': 'Duplikat ISBN', 'author': 'A', 'stock': '1',
            'isbn': isbn_existing
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'danger' in r.data

    def test_edit_buku_berhasil(self, admin_client, sample_book, app):
        r = admin_client.post(f'/admin/books/{sample_book}/edit', data={
            'title': 'Judul Sudah Diedit', 'author': 'Penulis Edit',
            'stock': '5', 'year': '2023', 'category': 'Edit'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'berhasil' in r.data or b'Judul Sudah Diedit' in r.data

    def test_edit_buku_not_found(self, admin_client):
        r = admin_client.post('/admin/books/99999/edit', data={
            'title': 'X', 'author': 'X', 'stock': '1'
        })
        assert r.status_code == 404

    def test_hapus_buku_berhasil(self, admin_client, app):
        """Buat buku baru lalu hapus."""
        with app.app_context():
            b = Book(title='Buku Hapus Test', author='Test', stock=1, available_stock=1)
            db.session.add(b)
            db.session.commit()
            bid = b.id
        r = admin_client.post(f'/admin/books/{bid}/delete', follow_redirects=True)
        assert r.status_code == 200
        assert b'berhasil' in r.data

    def test_hapus_buku_yang_sedang_dipinjam_ditolak(self, admin_client, pending_loan, sample_book):
        """Buku dengan pinjaman aktif/pending tidak bisa dihapus."""
        r = admin_client.post(f'/admin/books/{sample_book}/delete',
                              follow_redirects=True)
        assert r.status_code == 200
        assert b'Tidak dapat menghapus' in r.data or b'danger' in r.data

    def test_pencarian_buku(self, admin_client):
        r = admin_client.get('/admin/books?search=Python')
        assert r.status_code == 200

    def test_filter_buku_berdasarkan_kategori(self, admin_client):
        r = admin_client.get('/admin/books?category=Pemrograman')
        assert r.status_code == 200


# ══════════════════════════════════════════════════════════════════
# CRUD PENGGUNA
# ══════════════════════════════════════════════════════════════════

class TestCRUDPengguna:
    def test_daftar_pengguna_tampil(self, admin_client):
        r = admin_client.get('/admin/users')
        assert r.status_code == 200

    def test_tambah_pengguna_berhasil(self, admin_client, app):
        r = admin_client.post('/admin/users/add', data={
            'username': 'newadminuser', 'email': 'newadmin@test.com',
            'full_name': 'New Admin', 'password': 'Admin@9999',
            'role': 'user'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'berhasil' in r.data
        with app.app_context():
            u = User.query.filter_by(email='newadmin@test.com').first()
            if u:
                db.session.delete(u)
                db.session.commit()

    def test_tambah_pengguna_email_duplikat(self, admin_client):
        r = admin_client.post('/admin/users/add', data={
            'username': 'uniqueadm', 'email': 'user@test.com',
            'full_name': 'Test', 'password': 'Admin@1234', 'role': 'user'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'danger' in r.data

    def test_edit_pengguna_berhasil(self, admin_client, app):
        with app.app_context():
            u = User.query.filter_by(email='user@test.com').first()
            uid = u.id
        r = admin_client.post(f'/admin/users/{uid}/edit', data={
            'full_name': 'Nama Baru Edit', 'role': 'user', 'is_active': 'on'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'berhasil' in r.data

    def test_toggle_status_pengguna(self, admin_client, app):
        with app.app_context():
            u = User.query.filter_by(email='user@test.com').first()
            uid = u.id
            was_active = u.is_active
        r = admin_client.post(f'/admin/users/{uid}/toggle', follow_redirects=True)
        assert r.status_code == 200
        # Pulihkan
        admin_client.post(f'/admin/users/{uid}/toggle')
        with app.app_context():
            u = User.query.filter_by(id=uid).first()
            u.is_active = was_active
            db.session.commit()

    def test_admin_tidak_bisa_hapus_akun_sendiri(self, admin_client, app):
        with app.app_context():
            admin = User.query.filter_by(email='admin@sipinjam.com').first()
            aid = admin.id
        r = admin_client.post(f'/admin/users/{aid}/delete', follow_redirects=True)
        assert r.status_code == 200
        assert b'Tidak dapat menghapus akun sendiri' in r.data or b'danger' in r.data

    def test_hapus_pengguna_dengan_pinjaman_aktif_ditolak(self, admin_client, pending_loan, app):
        with app.app_context():
            u = User.query.filter_by(email='user@test.com').first()
            uid = u.id
        r = admin_client.post(f'/admin/users/{uid}/delete', follow_redirects=True)
        assert r.status_code == 200
        assert b'Tidak dapat menghapus' in r.data or b'danger' in r.data

    def test_pencarian_pengguna(self, admin_client):
        r = admin_client.get('/admin/users?search=test')
        assert r.status_code == 200


# ══════════════════════════════════════════════════════════════════
# MANAJEMEN PEMINJAMAN
# ══════════════════════════════════════════════════════════════════

class TestManajemenPeminjaman:
    def test_daftar_peminjaman_tampil(self, admin_client):
        r = admin_client.get('/admin/loans')
        assert r.status_code == 200

    def test_filter_peminjaman_per_status(self, admin_client):
        for status in ['pending', 'active', 'returned', 'overdue', 'rejected']:
            r = admin_client.get(f'/admin/loans?status={status}')
            assert r.status_code == 200

    def test_setujui_pinjaman(self, admin_client, pending_loan, app):
        r = admin_client.post(f'/admin/loans/{pending_loan}/approve',
                              follow_redirects=True)
        assert r.status_code == 200
        assert b'disetujui' in r.data or b'berhasil' in r.data
        # Kembalikan status untuk test lain
        with app.app_context():
            lo = Loan.query.get(pending_loan)
            if lo:
                lo.book.available_stock += 1
                lo.status = 'pending'
                db.session.commit()

    def test_tolak_pinjaman(self, admin_client, pending_loan, app):
        r = admin_client.post(f'/admin/loans/{pending_loan}/reject', data={
            'admin_notes': 'Stok tidak cukup untuk saat ini.'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'ditolak' in r.data or b'berhasil' in r.data
        # Pulihkan ke pending
        with app.app_context():
            lo = Loan.query.get(pending_loan)
            if lo:
                lo.status = 'pending'
                db.session.commit()

    def test_proses_pengembalian(self, admin_client, pending_loan, app):
        """Setujui dulu, lalu kembalikan."""
        admin_client.post(f'/admin/loans/{pending_loan}/approve')
        r = admin_client.post(f'/admin/loans/{pending_loan}/return',
                              follow_redirects=True)
        assert r.status_code == 200
        assert b'berhasil' in r.data

    def test_setujui_pinjaman_sudah_bukan_pending(self, admin_client, app, sample_book):
        """Tidak bisa menyetujui pinjaman yang sudah dikembalikan."""
        from datetime import date, timedelta
        with app.app_context():
            uid = User.query.filter_by(email='user@test.com').first().id
            lo = Loan(user_id=uid, book_id=sample_book,
                      loan_date=date.today(), due_date=date.today() + timedelta(days=14),
                      status='returned')
            db.session.add(lo)
            db.session.commit()
            lid = lo.id
        r = admin_client.post(f'/admin/loans/{lid}/approve', follow_redirects=True)
        assert r.status_code == 200
        assert b'warning' in r.data or b'tidak dalam status' in r.data
        with app.app_context():
            lo = Loan.query.get(lid)
            if lo:
                db.session.delete(lo)
                db.session.commit()


# ══════════════════════════════════════════════════════════════════
# LOG AKTIVITAS
# ══════════════════════════════════════════════════════════════════

class TestLogAktivitas:
    def test_halaman_log_tersedia(self, admin_client):
        r = admin_client.get('/admin/logs')
        assert r.status_code == 200
        assert b'Log' in r.data

    def test_filter_log_per_aksi(self, admin_client):
        r = admin_client.get('/admin/logs?action=LOGIN_SUCCESS')
        assert r.status_code == 200

    def test_login_sukses_tercatat(self, app, client):
        login(client, 'admin@sipinjam.com', 'Admin@123456')
        from app.models import ActivityLog
        with app.app_context():
            log = ActivityLog.query.filter_by(action='LOGIN_SUCCESS').first()
            assert log is not None
        logout(client)

    def test_login_gagal_tercatat(self, app, client):
        login(client, 'admin@sipinjam.com', 'SalahPassword!')
        from app.models import ActivityLog
        with app.app_context():
            log = ActivityLog.query.filter_by(action='LOGIN_FAILED').first()
            assert log is not None


# ══════════════════════════════════════════════════════════════════
# PROFIL ADMIN
# ══════════════════════════════════════════════════════════════════

class TestProfilAdmin:
    def test_profil_tampil(self, admin_client):
        r = admin_client.get('/admin/profile')
        assert r.status_code == 200

    def test_update_profil_berhasil(self, admin_client):
        r = admin_client.post('/admin/profile', data={
            'full_name': 'Administrator Baru', 'phone': '081111111111', 'address': 'Makassar'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'berhasil' in r.data
        # Kembalikan nama
        admin_client.post('/admin/profile', data={
            'full_name': 'Administrator', 'phone': '', 'address': ''
        })

    def test_ganti_password_admin_salah_current(self, admin_client):
        r = admin_client.post('/admin/profile', data={
            'full_name': 'Administrator',
            'current_password': 'SalahPassword!',
            'new_password': 'Baru@1234',
            'confirm_password': 'Baru@1234'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'tidak benar' in r.data or b'danger' in r.data
