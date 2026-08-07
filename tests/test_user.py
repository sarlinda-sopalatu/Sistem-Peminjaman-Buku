"""
test_user.py — Pengujian fitur pengguna biasa.

Kategori uji:
  - Dashboard & navigasi
  - Cari & pinjam buku
  - Riwayat pinjaman
  - Profil & ubah password
  - Validasi batas pinjam
"""
import pytest
from datetime import date, timedelta
from app import db
from app.models import User, Book, Loan
from tests.conftest import login, logout


# ══════════════════════════════════════════════════════════════════
# DASHBOARD & NAVIGASI
# ══════════════════════════════════════════════════════════════════

class TestDashboardUser:
    def test_dashboard_tersedia(self, user_client):
        r = user_client.get('/user/dashboard')
        assert r.status_code == 200
        assert b'Dashboard' in r.data or b'Selamat datang' in r.data

    def test_user_tidak_bisa_akses_admin(self, user_client):
        r = user_client.get('/admin/dashboard')
        assert r.status_code == 403

    def test_tamu_diarahkan_login(self, client):
        for url in ['/user/dashboard', '/user/books', '/user/loans', '/user/profile']:
            r = client.get(url, follow_redirects=False)
            assert r.status_code == 302, f"{url} harus redirect tamu"


# ══════════════════════════════════════════════════════════════════
# KATALOG BUKU
# ══════════════════════════════════════════════════════════════════

class TestBrowseBuku:
    def test_katalog_tampil(self, user_client):
        r = user_client.get('/user/books')
        assert r.status_code == 200

    def test_pencarian_buku_valid(self, user_client):
        r = user_client.get('/user/books?search=Python')
        assert r.status_code == 200

    def test_filter_kategori(self, user_client):
        r = user_client.get('/user/books?category=Pemrograman')
        assert r.status_code == 200

    def test_pencarian_kosong_tampil_semua(self, user_client):
        r = user_client.get('/user/books?search=')
        assert r.status_code == 200

    def test_admin_diblokir_dari_katalog_user(self, admin_client):
        """Admin yang coba akses /user/books harus dapat 403."""
        r = admin_client.get('/user/books')
        assert r.status_code == 403


# ══════════════════════════════════════════════════════════════════
# PINJAM BUKU
# ══════════════════════════════════════════════════════════════════

class TestPinjamBuku:
    def test_pinjam_buku_berhasil(self, user_client, sample_book, app):
        r = user_client.post(f'/user/books/{sample_book}/borrow', data={
            'notes': 'Untuk keperluan tugas kuliah'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'dikirim' in r.data or b'berhasil' in r.data or b'Menunggu' in r.data
        # Cleanup
        with app.app_context():
            uid = User.query.filter_by(email='user@test.com').first().id
            lo = Loan.query.filter_by(
                user_id=uid, book_id=sample_book, status='pending'
            ).first()
            if lo:
                db.session.delete(lo)
                db.session.commit()

    def test_pinjam_duplikat_ditolak(self, user_client, pending_loan, sample_book):
        """User tidak bisa pinjam buku yang sudah ada di pending/aktif."""
        r = user_client.post(f'/user/books/{sample_book}/borrow', data={},
                             follow_redirects=True)
        assert r.status_code == 200
        assert b'sudah memiliki' in r.data or b'warning' in r.data

    def test_pinjam_buku_tidak_tersedia(self, user_client, app):
        """Buku dengan stok 0 tidak bisa dipinjam."""
        with app.app_context():
            b = Book(title='Buku Habis', author='A', stock=0, available_stock=0)
            db.session.add(b)
            db.session.commit()
            bid = b.id
        r = user_client.post(f'/user/books/{bid}/borrow', data={},
                             follow_redirects=True)
        assert r.status_code == 200
        assert b'tidak tersedia' in r.data or b'warning' in r.data
        with app.app_context():
            b = Book.query.get(bid)
            if b:
                db.session.delete(b)
                db.session.commit()

    def test_batas_maksimal_pinjaman(self, user_client, app):
        """Pengguna tidak bisa meminjam lebih dari 3 buku sekaligus."""
        from app.models import ActivityLog
        with app.app_context():
            uid = User.query.filter_by(email='user@test.com').first().id
            books = []
            loans_created = []
            for i in range(3):
                b = Book(title=f'Buku Limit {i}', author='A',
                         stock=1, available_stock=1)
                db.session.add(b)
                db.session.flush()
                lo = Loan(
                    user_id=uid, book_id=b.id,
                    loan_date=date.today(),
                    due_date=date.today() + timedelta(days=14),
                    status='active'
                )
                db.session.add(lo)
                books.append(b.id)
                loans_created.append(lo)
            db.session.commit()
            book_ids = [b_id for b_id in books]
            loan_ids = [lo.id for lo in loans_created]

        # Coba pinjam buku ke-4
        with app.app_context():
            extra_book = Book(title='Buku Extra', author='X', stock=2, available_stock=2)
            db.session.add(extra_book)
            db.session.commit()
            ebid = extra_book.id

        r = user_client.post(f'/user/books/{ebid}/borrow', data={},
                             follow_redirects=True)
        assert r.status_code == 200
        assert b'maksimal' in r.data or b'warning' in r.data

        # Cleanup
        with app.app_context():
            for lid in loan_ids:
                lo = Loan.query.get(lid)
                if lo:
                    db.session.delete(lo)
            for bid in book_ids:
                b = Book.query.get(bid)
                if b:
                    db.session.delete(b)
            extra = Book.query.get(ebid)
            if extra:
                db.session.delete(extra)
            db.session.commit()

    def test_pinjam_buku_tidak_ditemukan(self, user_client):
        r = user_client.post('/user/books/99999/borrow', data={})
        assert r.status_code == 404


# ══════════════════════════════════════════════════════════════════
# RIWAYAT PEMINJAMAN
# ══════════════════════════════════════════════════════════════════

class TestRiwayatPinjaman:
    def test_halaman_pinjaman_saya_tampil(self, user_client):
        r = user_client.get('/user/loans')
        assert r.status_code == 200

    def test_filter_status_pinjaman(self, user_client):
        for s in ['pending', 'active', 'returned', 'rejected', 'overdue']:
            r = user_client.get(f'/user/loans?status={s}')
            assert r.status_code == 200

    def test_batalkan_pinjaman_pending(self, user_client, pending_loan, app):
        r = user_client.post(f'/user/loans/{pending_loan}/cancel',
                             follow_redirects=True)
        assert r.status_code == 200
        assert b'dibatalkan' in r.data or b'info' in r.data
        # Pulihkan
        with app.app_context():
            lo = Loan.query.get(pending_loan)
            if lo:
                lo.status = 'pending'
                db.session.commit()

    def test_tidak_bisa_batalkan_pinjaman_aktif(self, user_client, app, sample_book):
        with app.app_context():
            uid = User.query.filter_by(email='user@test.com').first().id
            lo = Loan(user_id=uid, book_id=sample_book,
                      loan_date=date.today(),
                      due_date=date.today() + timedelta(days=14),
                      status='active')
            db.session.add(lo)
            db.session.commit()
            lid = lo.id
        try:
            r = user_client.post(f'/user/loans/{lid}/cancel', follow_redirects=True)
            assert r.status_code == 200
            assert b'warning' in r.data or b'tidak dapat dibatalkan' in r.data or b'Hanya' in r.data
        finally:
            with app.app_context():
                lo = Loan.query.get(lid)
                if lo:
                    db.session.delete(lo)
                db.session.commit()


# ══════════════════════════════════════════════════════════════════
# PROFIL PENGGUNA
# ══════════════════════════════════════════════════════════════════

class TestProfilUser:
    def test_halaman_profil_tampil(self, user_client):
        r = user_client.get('/user/profile')
        assert r.status_code == 200

    def test_update_profil_berhasil(self, user_client):
        r = user_client.post('/user/profile', data={
            'full_name': 'Nama Diperbarui', 'phone': '082299998888', 'address': 'Makassar'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'berhasil' in r.data

    def test_update_profil_nama_kosong_ditolak(self, user_client):
        r = user_client.post('/user/profile', data={
            'full_name': '', 'phone': '', 'address': ''
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'danger' in r.data

    def test_ganti_password_berhasil(self, user_client, app):
        r = user_client.post('/user/profile', data={
            'full_name': 'Pengguna Test',
            'current_password': 'Test@1234',
            'new_password': 'Baru@5678',
            'confirm_password': 'Baru@5678'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'berhasil' in r.data
        # Kembalikan password lama
        user_client.post('/user/profile', data={
            'full_name': 'Pengguna Test',
            'current_password': 'Baru@5678',
            'new_password': 'Test@1234',
            'confirm_password': 'Test@1234'
        })

    def test_ganti_password_current_salah(self, user_client):
        r = user_client.post('/user/profile', data={
            'full_name': 'Pengguna Test',
            'current_password': 'SalahBanget!',
            'new_password': 'Baru@1234',
            'confirm_password': 'Baru@1234'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'tidak benar' in r.data or b'danger' in r.data

    def test_konfirmasi_password_tidak_cocok(self, user_client):
        r = user_client.post('/user/profile', data={
            'full_name': 'Pengguna Test',
            'current_password': 'Test@1234',
            'new_password': 'Baru@1234',
            'confirm_password': 'Berbeda@999'
        }, follow_redirects=True)
        assert r.status_code == 200
        assert b'cocok' in r.data or b'danger' in r.data
