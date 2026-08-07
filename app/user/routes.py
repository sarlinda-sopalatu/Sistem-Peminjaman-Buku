import re
from datetime import datetime, date, timedelta

from flask import render_template, redirect, url_for, flash, request, current_app, abort
from flask_login import login_required, current_user

from app import db
from app.models import User, Book, Loan, ActivityLog
from app.user import user


# ------------------------------------------------------------------ #
# Helpers                                                              #
# ------------------------------------------------------------------ #

def _get_ip() -> str:
    return request.environ.get('HTTP_X_REAL_IP', request.remote_addr) or '0.0.0.0'


def _log(user_id, action: str, details: str) -> None:
    entry = ActivityLog(user_id=user_id, action=action,
                        details=details, ip_address=_get_ip())
    db.session.add(entry)
    db.session.commit()


def _require_regular_user():
    """Blokir admin dari halaman pengguna biasa."""
    if current_user.role == 'admin':
        abort(403)


def _sync_overdue_for_user(uid: int):
    expired = Loan.query.filter(
        Loan.user_id == uid, Loan.status == 'active', Loan.due_date < date.today()
    ).all()
    for loan in expired:
        loan.status = 'overdue'
    if expired:
        db.session.commit()


PHONE_RE = re.compile(r'^[0-9+\-\s]{10,15}$')
PASSWORD_RE_UPPER = re.compile(r'[A-Z]')
PASSWORD_RE_DIGIT = re.compile(r'[0-9]')

MAX_ACTIVE_LOANS = 3   # Pembatasan proses bisnis: maksimal 3 buku sekaligus


# ================================================================== #
# DASHBOARD PENGGUNA                                                   #
# ================================================================== #

@user.route('/dashboard')
@login_required
def dashboard():
    _require_regular_user()
    _sync_overdue_for_user(current_user.id)

    stats = dict(
        active=Loan.query.filter(Loan.user_id == current_user.id,
                                 Loan.status == 'active').count(),
        pending=Loan.query.filter(Loan.user_id == current_user.id,
                                  Loan.status == 'pending').count(),
        overdue=Loan.query.filter(Loan.user_id == current_user.id,
                                  Loan.status == 'overdue').count(),
        returned=Loan.query.filter(Loan.user_id == current_user.id,
                                   Loan.status == 'returned').count(),
        total=Loan.query.filter(Loan.user_id == current_user.id).count(),
    )
    recent = Loan.query.filter_by(user_id=current_user.id)\
        .order_by(Loan.created_at.desc()).limit(5).all()

    return render_template('user/dashboard.html', stats=stats, recent_loans=recent)


# ================================================================== #
# CARI & PINJAM BUKU                                                   #
# ================================================================== #

@user.route('/books')
@login_required
def browse_books():
    _require_regular_user()

    search = request.args.get('search', '').strip()[:100]
    category = request.args.get('category', '')
    page = request.args.get('page', 1, type=int)

    q = Book.query
    if search:
        q = q.filter(db.or_(
            Book.title.ilike(f'%{search}%'),
            Book.author.ilike(f'%{search}%'),
            Book.isbn.ilike(f'%{search}%')
        ))
    if category:
        q = q.filter(Book.category == category)

    books = q.order_by(Book.title).paginate(page=page, per_page=12)
    categories = sorted([r[0] for r in db.session.query(Book.category).distinct().all() if r[0]])

    # Himpun ID buku yang sedang dipinjam / menunggu oleh user ini
    active_book_ids = {
        r[0] for r in db.session.query(Loan.book_id).filter(
            Loan.user_id == current_user.id,
            Loan.status.in_(['active', 'pending', 'overdue'])
        ).all()
    }

    return render_template('user/browse_books.html',
                           books=books, search=search,
                           categories=categories, selected_category=category,
                           active_book_ids=active_book_ids)


@user.route('/books/<int:bid>/borrow', methods=['POST'])
@login_required
def borrow_book(bid):
    _require_regular_user()

    book = Book.query.get_or_404(bid)

    # Validasi stok
    if book.available_stock <= 0:
        flash('Maaf, buku ini sedang tidak tersedia.', 'warning')
        return redirect(url_for('user.browse_books'))

    # Cegah peminjaman ganda untuk buku yang sama
    dup = Loan.query.filter(
        Loan.user_id == current_user.id, Loan.book_id == bid,
        Loan.status.in_(['active', 'pending', 'overdue'])
    ).first()
    if dup:
        flash('Anda sudah memiliki pinjaman aktif untuk buku ini.', 'warning')
        return redirect(url_for('user.browse_books'))

    # Pembatasan jumlah pinjaman aktif
    active_count = Loan.query.filter(
        Loan.user_id == current_user.id,
        Loan.status.in_(['active', 'pending', 'overdue'])
    ).count()
    if active_count >= MAX_ACTIVE_LOANS:
        flash(f'Batas maksimal {MAX_ACTIVE_LOANS} buku aktif tercapai. '
              'Kembalikan buku terlebih dahulu.', 'warning')
        return redirect(url_for('user.browse_books'))

    notes = request.form.get('notes', '').strip()[:500]

    loan = Loan(
        user_id=current_user.id,
        book_id=bid,
        loan_date=date.today(),
        due_date=date.today() + timedelta(days=14),
        status='pending',
        notes=notes
    )
    db.session.add(loan)
    db.session.commit()

    _log(current_user.id, 'LOAN_REQUESTED',
         f'Permintaan pinjam: {book.title}')
    flash('Permintaan peminjaman dikirim. Menunggu persetujuan admin.', 'success')
    return redirect(url_for('user.my_loans'))


# ================================================================== #
# RIWAYAT PEMINJAMAN SAYA                                             #
# ================================================================== #

@user.route('/loans')
@login_required
def my_loans():
    _require_regular_user()
    _sync_overdue_for_user(current_user.id)

    status_f = request.args.get('status', '')
    page = request.args.get('page', 1, type=int)

    # Pemeriksaan kepemilikan data: hanya loan milik user sendiri
    q = Loan.query.filter_by(user_id=current_user.id)
    if status_f:
        q = q.filter(Loan.status == status_f)

    loans = q.order_by(Loan.created_at.desc()).paginate(page=page, per_page=10)
    return render_template('user/my_loans.html', loans=loans, status_filter=status_f)


@user.route('/loans/<int:lid>/cancel', methods=['POST'])
@login_required
def cancel_loan(lid):
    _require_regular_user()

    # Pemeriksaan kepemilikan data (mencegah IDOR)
    loan = Loan.query.filter_by(id=lid, user_id=current_user.id).first_or_404()

    if loan.status != 'pending':
        flash('Hanya permintaan dengan status menunggu yang dapat dibatalkan.', 'warning')
        return redirect(url_for('user.my_loans'))

    loan.status = 'rejected'
    loan.admin_notes = 'Dibatalkan oleh peminjam.'
    loan.updated_at = datetime.utcnow()
    db.session.commit()
    _log(current_user.id, 'LOAN_CANCELLED', f'Pinjaman #{lid} dibatalkan oleh peminjam')
    flash('Permintaan peminjaman dibatalkan.', 'info')
    return redirect(url_for('user.my_loans'))


# ================================================================== #
# PROFIL PENGGUNA                                                      #
# ================================================================== #

@user.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()[:200]
        phone = request.form.get('phone', '').strip()[:20]
        address = request.form.get('address', '').strip()[:500]
        cur_pwd = request.form.get('current_password', '')
        new_pwd = request.form.get('new_password', '')
        conf_pwd = request.form.get('confirm_password', '')

        errors = []
        if not full_name or len(full_name) < 2:
            errors.append('Nama lengkap tidak valid.')
        if phone and not PHONE_RE.match(phone):
            errors.append('Format nomor telepon tidak valid.')

        if new_pwd:
            if not cur_pwd:
                errors.append('Password saat ini harus diisi.')
            elif not current_user.check_password(cur_pwd):
                errors.append('Password saat ini tidak benar.')
                _log(current_user.id, 'PASSWORD_CHANGE_FAILED',
                     'Pengguna memasukkan password lama yang salah')
            if len(new_pwd) < 8:
                errors.append('Password baru minimal 8 karakter.')
            elif not PASSWORD_RE_UPPER.search(new_pwd):
                errors.append('Password baru harus mengandung huruf kapital.')
            elif not PASSWORD_RE_DIGIT.search(new_pwd):
                errors.append('Password baru harus mengandung angka.')
            if new_pwd != conf_pwd:
                errors.append('Konfirmasi password tidak cocok.')

        if errors:
            for err in errors:
                flash(err, 'danger')
        else:
            current_user.full_name = full_name
            current_user.phone = phone
            current_user.address = address
            current_user.updated_at = datetime.utcnow()
            if new_pwd:
                current_user.set_password(new_pwd)
                _log(current_user.id, 'PASSWORD_CHANGED', 'Password pengguna diubah')
            db.session.commit()
            _log(current_user.id, 'PROFILE_UPDATED',
                 f'Profil diperbarui: {current_user.email}')
            flash('Profil berhasil diperbarui.', 'success')

    _sync_overdue_for_user(current_user.id)
    loan_stats = dict(
        total=Loan.query.filter_by(user_id=current_user.id).count(),
        active=Loan.query.filter(Loan.user_id == current_user.id,
                                 Loan.status.in_(['active', 'overdue'])).count(),
        returned=Loan.query.filter_by(user_id=current_user.id, status='returned').count()
    )
    return render_template('user/profile.html', loan_stats=loan_stats)
