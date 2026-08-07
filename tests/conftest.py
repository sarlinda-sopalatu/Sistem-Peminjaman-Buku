"""
conftest.py — Konfigurasi dan fixtures untuk semua test SiPinjam.

PENTING: env vars di-set DI SINI sebelum import app
agar load_dotenv() tidak menimpa nilai test.
"""
import os
import tempfile
import pytest
from datetime import date, timedelta

# ── 1. Set variabel lingkungan test SEBELUM import app ────────────
_db_fd, _db_path = tempfile.mkstemp(suffix='.db', prefix='sipinjam_test_')
os.close(_db_fd)

os.environ['SECRET_KEY']        = 'test-secret-key-sipinjam-2026-only-for-testing'
os.environ['DATABASE_URL']      = f'sqlite:///{_db_path}'
os.environ['ADMIN_EMAIL']       = 'admin@sipinjam.com'
os.environ['ADMIN_PASSWORD']    = 'Admin@123456'

# ── 2. Import app (setelah env vars diset) ─────────────────────────
from app import create_app, db as _db          # noqa: E402
from app.models import User, Book, Loan, ActivityLog  # noqa: E402


# ══════════════════════════════════════════════════════════════════
# FIXTURES UTAMA
# ══════════════════════════════════════════════════════════════════

@pytest.fixture(scope='session')
def app():
    """App Flask dengan konfigurasi testing (CSRF dimatikan)."""
    application = create_app()
    application.config['TESTING'] = True
    application.config['WTF_CSRF_ENABLED'] = False   # dimatikan untuk functional test
    return application


@pytest.fixture(scope='session', autouse=True)
def seed_test_user(app):
    """Buat satu pengguna biasa untuk semua test."""
    with app.app_context():
        if not User.query.filter_by(email='user@test.com').first():
            u = User(
                username='testuser', email='user@test.com',
                full_name='Pengguna Test', role='user', is_active=True
            )
            u.set_password('Test@1234')
            _db.session.add(u)
            _db.session.commit()
    yield
    # Bersihkan database test saat sesi selesai
    with app.app_context():
        _db.drop_all()
    try:
        os.unlink(_db_path)
    except OSError:
        pass


@pytest.fixture
def client(app):
    """Test client baru untuk setiap test (tidak mewarisi sesi login)."""
    with app.test_client() as c:
        yield c


@pytest.fixture
def admin_client(app):
    """Test client yang sudah login sebagai admin."""
    with app.test_client() as c:
        c.post('/auth/login', data={
            'email': 'admin@sipinjam.com',
            'password': 'Admin@123456'
        })
        yield c


@pytest.fixture
def user_client(app):
    """Test client yang sudah login sebagai pengguna biasa."""
    with app.test_client() as c:
        c.post('/auth/login', data={
            'email': 'user@test.com',
            'password': 'Test@1234'
        })
        yield c


@pytest.fixture
def sample_book(app):
    """Buat buku contoh dan kembalikan setelah test selesai."""
    with app.app_context():
        book = Book(
            title='Buku Test Otomatis', author='Penulis Test',
            isbn='999-test-001', category='Testing',
            stock=3, available_stock=3
        )
        _db.session.add(book)
        _db.session.commit()
        bid = book.id
    yield bid
    with app.app_context():
        # Hapus semua pinjaman terkait dulu agar tidak ada FK violation
        _db.session.query(Loan).filter_by(book_id=bid).delete()
        _db.session.commit()
        b = Book.query.get(bid)
        if b:
            _db.session.delete(b)
            _db.session.commit()


@pytest.fixture
def pending_loan(app, sample_book):
    """Buat pinjaman dengan status pending."""
    with app.app_context():
        uid = User.query.filter_by(email='user@test.com').first().id
        loan = Loan(
            user_id=uid, book_id=sample_book,
            loan_date=date.today(),
            due_date=date.today() + timedelta(days=14),
            status='pending'
        )
        _db.session.add(loan)
        _db.session.commit()
        lid = loan.id
    yield lid
    with app.app_context():
        lo = Loan.query.get(lid)
        if lo:
            _db.session.delete(lo)
            _db.session.commit()


# ══════════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ══════════════════════════════════════════════════════════════════

def login(client, email, password):
    return client.post('/auth/login', data={
        'email': email, 'password': password
    }, follow_redirects=True)


def logout(client):
    return client.get('/auth/logout', follow_redirects=True)


def assert_requires_login(client, url, method='GET'):
    if method == 'GET':
        r = client.get(url)
    else:
        r = client.post(url, data={})
    assert r.status_code in (302, 401), \
        f"{url} seharusnya redirect ke login, dapat {r.status_code}"
