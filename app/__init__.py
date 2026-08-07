import os
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler
from flask import Flask, render_template
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from dotenv import load_dotenv

load_dotenv()

db = SQLAlchemy()
bcrypt = Bcrypt()
login_manager = LoginManager()
csrf = CSRFProtect()


def create_app():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app = Flask(
        __name__,
        template_folder=os.path.join(base_dir, 'templates'),
        static_folder=os.path.join(base_dir, 'static')
    )

    # ------------------------------------------------------------------ #
    # Konfigurasi                                                          #
    # ------------------------------------------------------------------ #
    secret = os.environ.get('SECRET_KEY')
    if not secret:
        raise RuntimeError("SECRET_KEY belum diatur di environment variables (.env)")
    app.config['SECRET_KEY'] = secret

    app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get(
        'DATABASE_URL', f"sqlite:///{os.path.join(base_dir, 'library.db')}"
    )
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # Keamanan session cookie
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['PERMANENT_SESSION_LIFETIME'] = 1800  # 30 menit
    app.config['WTF_CSRF_ENABLED'] = True

    # ------------------------------------------------------------------ #
    # Inisialisasi ekstensi                                                #
    # ------------------------------------------------------------------ #
    db.init_app(app)
    bcrypt.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Silakan login untuk mengakses halaman ini.'
    login_manager.login_message_category = 'warning'

    # ------------------------------------------------------------------ #
    # Logging aplikasi                                                     #
    # ------------------------------------------------------------------ #
    logs_dir = os.path.join(base_dir, 'logs')
    if not os.path.exists(logs_dir):
        os.makedirs(logs_dir)
    file_handler = RotatingFileHandler(
        os.path.join(logs_dir, 'app.log'), maxBytes=524288, backupCount=10
    )
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s [%(name)s:%(lineno)d] %(message)s'
    ))
    file_handler.setLevel(logging.INFO)
    app.logger.addHandler(file_handler)
    app.logger.setLevel(logging.INFO)

    # ------------------------------------------------------------------ #
    # Jinja2 globals                                                       #
    # ------------------------------------------------------------------ #
    app.jinja_env.globals['now'] = datetime.utcnow

    # ------------------------------------------------------------------ #
    # Blueprints                                                           #
    # ------------------------------------------------------------------ #
    from app.auth import auth as auth_bp
    from app.admin import admin as admin_bp
    from app.user import user as user_bp
    from app.main import main as main_bp

    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(user_bp, url_prefix='/user')
    app.register_blueprint(main_bp)

    # ------------------------------------------------------------------ #
    # Error handlers                                                       #
    # ------------------------------------------------------------------ #
    @app.errorhandler(403)
    def forbidden(e):
        return render_template('errors/403.html'), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def internal_error(e):
        db.session.rollback()
        app.logger.error(f'Server Error: {e}')
        return render_template('errors/500.html'), 500

    # ------------------------------------------------------------------ #
    # Inisialisasi database & data awal                                    #
    # ------------------------------------------------------------------ #
    with app.app_context():
        db.create_all()
        _seed_default_admin(app)
        _seed_sample_books()

    return app


def _seed_default_admin(app):
    """Buat akun admin default jika belum ada."""
    from app.models import User
    admin_email = os.environ.get('ADMIN_EMAIL', 'admin@sipinjam.com')
    if not User.query.filter_by(email=admin_email).first():
        admin_pwd = os.environ.get('ADMIN_PASSWORD', 'Admin@123456')
        admin_user = User(
            username='admin',
            email=admin_email,
            full_name='Administrator',
            role='admin',
            is_active=True
        )
        admin_user.set_password(admin_pwd)
        db.session.add(admin_user)
        db.session.commit()
        app.logger.info(f'Akun admin default dibuat: {admin_email}')


def _seed_sample_books():
    """Tambah beberapa buku contoh jika database kosong."""
    from app.models import Book
    if Book.query.count() == 0:
        sample_books = [
            Book(title='Pemrograman Web dengan Python Flask', author='Ahmad Fauzi',
                 isbn='978-602-1234-01-1', publisher='Penerbit Andi', year=2023,
                 category='Pemrograman', stock=5, available_stock=5,
                 description='Panduan lengkap membangun aplikasi web menggunakan Python Flask.'),
            Book(title='Keamanan Aplikasi Web', author='Budi Santoso',
                 isbn='978-602-1234-02-8', publisher='Informatika', year=2022,
                 category='Keamanan', stock=3, available_stock=3,
                 description='Panduan lengkap tentang keamanan aplikasi web dan OWASP Top 10.'),
            Book(title='Basis Data Relasional', author='Citra Dewi',
                 isbn='978-602-1234-03-5', publisher='Erlangga', year=2021,
                 category='Basis Data', stock=4, available_stock=4,
                 description='Konsep dan implementasi basis data relasional dengan SQL.'),
            Book(title='Algoritma dan Struktur Data', author='Doni Wijaya',
                 isbn='978-602-1234-04-2', publisher='Penerbit Andi', year=2023,
                 category='Algoritma', stock=6, available_stock=6,
                 description='Dasar-dasar algoritma dan struktur data untuk pemrograman.'),
            Book(title='Machine Learning dengan Python', author='Eka Putra',
                 isbn='978-602-1234-05-9', publisher='Informatika', year=2024,
                 category='Kecerdasan Buatan', stock=2, available_stock=2,
                 description='Pengenalan machine learning menggunakan library Python.'),
            Book(title='Jaringan Komputer', author='Fahmi Hidayat',
                 isbn='978-602-1234-06-6', publisher='Erlangga', year=2022,
                 category='Jaringan', stock=4, available_stock=4,
                 description='Konsep dasar dan implementasi jaringan komputer.'),
        ]
        db.session.add_all(sample_books)
        db.session.commit()
