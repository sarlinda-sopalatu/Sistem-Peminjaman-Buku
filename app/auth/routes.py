import re
from datetime import datetime

from flask import render_template, redirect, url_for, flash, request, current_app
from flask_login import login_user, logout_user, login_required, current_user

from app import db
from app.models import User, ActivityLog
from app.auth import auth


# ------------------------------------------------------------------ #
# Helpers                                                              #
# ------------------------------------------------------------------ #

def _get_ip() -> str:
    return request.environ.get('HTTP_X_REAL_IP', request.remote_addr) or '0.0.0.0'


def _log(user_id, action: str, details: str) -> None:
    """Catat aktivitas keamanan ke database (security logging)."""
    entry = ActivityLog(user_id=user_id, action=action,
                        details=details, ip_address=_get_ip())
    db.session.add(entry)
    db.session.commit()


EMAIL_RE = re.compile(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$')
USERNAME_RE = re.compile(r'^[a-zA-Z0-9_]{3,20}$')
PHONE_RE = re.compile(r'^[0-9+\-\s]{10,15}$')
PASSWORD_RE_UPPER = re.compile(r'[A-Z]')
PASSWORD_RE_DIGIT = re.compile(r'[0-9]')


# ------------------------------------------------------------------ #
# Login                                                                #
# ------------------------------------------------------------------ #

@auth.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('admin.dashboard') if current_user.role == 'admin'
                        else url_for('user.dashboard'))

    if request.method == 'POST':
        # Sanitasi input
        email = request.form.get('email', '').strip()[:120]
        password = request.form.get('password', '')
        remember = bool(request.form.get('remember'))

        # Validasi format — tidak mengekspos info sensitif ke user
        if not email or not EMAIL_RE.match(email):
            flash('Email atau password tidak valid.', 'danger')
            _log(None, 'LOGIN_FAILED', f'Format email tidak valid: {email}')
            return render_template('auth/login.html')

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(password):
            if not user.is_active:
                flash('Akun Anda dinonaktifkan. Hubungi administrator.', 'danger')
                _log(user.id, 'LOGIN_BLOCKED', f'Akun nonaktif mencoba login: {email}')
                return render_template('auth/login.html')

            login_user(user, remember=remember)
            _log(user.id, 'LOGIN_SUCCESS', f'Login berhasil: {email}')
            current_app.logger.info(f'[LOGIN_SUCCESS] {email} dari {_get_ip()}')

            # Lindungi terhadap open-redirect
            next_page = request.args.get('next', '')
            if next_page and next_page.startswith('/'):
                return redirect(next_page)
            return redirect(url_for('admin.dashboard') if user.role == 'admin'
                            else url_for('user.dashboard'))

        flash('Email atau password tidak valid.', 'danger')
        _log(None, 'LOGIN_FAILED', f'Percobaan login gagal: {email}')
        current_app.logger.warning(f'[LOGIN_FAILED] {email} dari {_get_ip()}')

    return render_template('auth/login.html')


# ------------------------------------------------------------------ #
# Register                                                             #
# ------------------------------------------------------------------ #

@auth.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))

    form_data = {}

    if request.method == 'POST':
        username = request.form.get('username', '').strip()[:80]
        email = request.form.get('email', '').strip()[:120]
        full_name = request.form.get('full_name', '').strip()[:200]
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        phone = request.form.get('phone', '').strip()[:20]
        address = request.form.get('address', '').strip()[:500]

        form_data = dict(username=username, email=email, full_name=full_name,
                         phone=phone, address=address)
        errors = []

        # Validasi sisi server (secure coding)
        if not USERNAME_RE.match(username):
            errors.append('Username hanya boleh huruf, angka, underscore, 3–20 karakter.')
        if not email or not EMAIL_RE.match(email):
            errors.append('Format email tidak valid.')
        if not full_name or len(full_name) < 2:
            errors.append('Nama lengkap minimal 2 karakter.')
        if not password or len(password) < 8:
            errors.append('Password minimal 8 karakter.')
        elif not PASSWORD_RE_UPPER.search(password):
            errors.append('Password harus mengandung minimal satu huruf kapital.')
        elif not PASSWORD_RE_DIGIT.search(password):
            errors.append('Password harus mengandung minimal satu angka.')
        if password != confirm:
            errors.append('Konfirmasi password tidak cocok.')
        if phone and not PHONE_RE.match(phone):
            errors.append('Format nomor telepon tidak valid (10–15 karakter).')

        # Cek keunikan
        if not errors:
            if User.query.filter_by(username=username).first():
                errors.append('Username sudah digunakan.')
            if User.query.filter_by(email=email).first():
                errors.append('Email sudah terdaftar.')

        if errors:
            for err in errors:
                flash(err, 'danger')
            return render_template('auth/register.html', form_data=form_data)

        new_user = User(username=username, email=email, full_name=full_name,
                        phone=phone, address=address, role='user', is_active=True)
        new_user.set_password(password)   # bcrypt hash
        db.session.add(new_user)
        db.session.commit()

        _log(new_user.id, 'REGISTER', f'Pendaftaran akun baru: {email}')
        current_app.logger.info(f'[REGISTER] Akun baru: {email}')
        flash('Registrasi berhasil! Silakan login.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register.html', form_data=form_data)


# ------------------------------------------------------------------ #
# Logout                                                               #
# ------------------------------------------------------------------ #

@auth.route('/logout')
@login_required
def logout():
    _log(current_user.id, 'LOGOUT', f'Logout: {current_user.email}')
    current_app.logger.info(f'[LOGOUT] {current_user.email} dari {_get_ip()}')
    logout_user()
    flash('Anda berhasil logout.', 'info')
    return redirect(url_for('auth.login'))
