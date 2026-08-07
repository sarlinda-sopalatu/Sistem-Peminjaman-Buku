import re
from datetime import datetime, date, timedelta
from functools import wraps

from flask import render_template, redirect, url_for, flash, request, current_app, abort
from flask_login import login_required, current_user

from app import db
from app.models import User, Book, Loan, ActivityLog
from app.admin import admin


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


def admin_required(f):
    """Dekorator pembatasan hak akses berbasis peran (role-based access control)."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for('auth.login'))
        if current_user.role != 'admin':
            _log(current_user.id, 'ACCESS_DENIED',
                 f'Akses admin ditolak untuk {current_user.email}: {request.path}')
            current_app.logger.warning(
                f'[ACCESS_DENIED] {current_user.email} mencoba akses admin: {request.path}')
            abort(403)
        return f(*args, **kwargs)
    return decorated


EMAIL_RE = re.compile(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$')
USERNAME_RE = re.compile(r'^[a-zA-Z0-9_]{3,20}$')
PASSWORD_RE_UPPER = re.compile(r'[A-Z]')
PASSWORD_RE_DIGIT = re.compile(r'[0-9]')


def _sync_overdue():
    """Perbarui status pinjaman yang melewati tanggal jatuh tempo."""
    expired = Loan.query.filter(
        Loan.status == 'active', Loan.due_date < date.today()
    ).all()
    for loan in expired:
        loan.status = 'overdue'
    if expired:
        db.session.commit()


# ================================================================== #
# DASHBOARD                                                            #
# ================================================================== #

@admin.route('/dashboard')
@login_required
@admin_required
def dashboard():
    _sync_overdue()
    stats = dict(
        total_users=User.query.filter_by(role='user').count(),
        total_books=Book.query.count(),
        active_loans=Loan.query.filter_by(status='active').count(),
        pending_loans=Loan.query.filter_by(status='pending').count(),
        overdue_loans=Loan.query.filter_by(status='overdue').count(),
        returned_loans=Loan.query.filter_by(status='returned').count(),
    )
    recent_logs = ActivityLog.query.order_by(ActivityLog.timestamp.desc()).limit(10).all()
    return render_template('admin/dashboard.html', stats=stats, recent_logs=recent_logs)


# ================================================================== #
# KELOLA PENGGUNA                                                      #
# ================================================================== #

@admin.route('/users')
@login_required
@admin_required
def manage_users():
    search = request.args.get('search', '').strip()[:100]
    page = request.args.get('page', 1, type=int)

    q = User.query.filter(User.role != 'admin')
    if search:
        q = q.filter(db.or_(
            User.username.ilike(f'%{search}%'),
            User.email.ilike(f'%{search}%'),
            User.full_name.ilike(f'%{search}%')
        ))
    users = q.order_by(User.created_at.desc()).paginate(page=page, per_page=10)
    return render_template('admin/manage_users.html', users=users, search=search)


@admin.route('/users/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_user():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()[:80]
        email = request.form.get('email', '').strip()[:120]
        full_name = request.form.get('full_name', '').strip()[:200]
        password = request.form.get('password', '')
        phone = request.form.get('phone', '').strip()[:20]
        address = request.form.get('address', '').strip()[:500]
        role = request.form.get('role', 'user')

        errors = []
        if not USERNAME_RE.match(username):
            errors.append('Username tidak valid.')
        if not email or not EMAIL_RE.match(email):
            errors.append('Email tidak valid.')
        if not full_name or len(full_name) < 2:
            errors.append('Nama lengkap tidak valid.')
        if not password or len(password) < 8:
            errors.append('Password minimal 8 karakter.')
        if role not in ('admin', 'user'):
            errors.append('Peran tidak valid.')

        if not errors:
            if User.query.filter_by(username=username).first():
                errors.append('Username sudah digunakan.')
            if User.query.filter_by(email=email).first():
                errors.append('Email sudah terdaftar.')

        if errors:
            for err in errors:
                flash(err, 'danger')
        else:
            u = User(username=username, email=email, full_name=full_name,
                     phone=phone, address=address, role=role, is_active=True)
            u.set_password(password)
            db.session.add(u)
            db.session.commit()
            _log(current_user.id, 'USER_CREATED', f'Admin membuat pengguna: {email}')
            flash('Pengguna berhasil ditambahkan.', 'success')
            return redirect(url_for('admin.manage_users'))

    return render_template('admin/add_edit_user.html', user_obj=None, action='add')


@admin.route('/users/<int:uid>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_user(uid):
    # Pastikan tidak dapat memanipulasi data admin lain via IDOR
    user_obj = User.query.get_or_404(uid)

    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()[:200]
        phone = request.form.get('phone', '').strip()[:20]
        address = request.form.get('address', '').strip()[:500]
        role = request.form.get('role', 'user')
        is_active = request.form.get('is_active') == 'on'

        errors = []
        if not full_name or len(full_name) < 2:
            errors.append('Nama lengkap tidak valid.')
        if role not in ('admin', 'user'):
            errors.append('Peran tidak valid.')

        if errors:
            for err in errors:
                flash(err, 'danger')
        else:
            old_role = user_obj.role
            user_obj.full_name = full_name
            user_obj.phone = phone
            user_obj.address = address
            user_obj.role = role
            user_obj.is_active = is_active
            user_obj.updated_at = datetime.utcnow()
            db.session.commit()

            if old_role != role:
                _log(current_user.id, 'ROLE_CHANGED',
                     f'Peran {user_obj.email} diubah {old_role}→{role}')
            _log(current_user.id, 'USER_UPDATED', f'Data pengguna {user_obj.email} diperbarui')
            flash('Data pengguna berhasil diperbarui.', 'success')
            return redirect(url_for('admin.manage_users'))

    return render_template('admin/add_edit_user.html', user_obj=user_obj, action='edit')


@admin.route('/users/<int:uid>/delete', methods=['POST'])
@login_required
@admin_required
def delete_user(uid):
    user_obj = User.query.get_or_404(uid)
    if user_obj.id == current_user.id:
        flash('Tidak dapat menghapus akun sendiri.', 'danger')
        return redirect(url_for('admin.manage_users'))
    active = Loan.query.filter(
        Loan.user_id == uid, Loan.status.in_(['active', 'pending', 'overdue'])
    ).count()
    if active > 0:
        flash('Tidak dapat menghapus pengguna yang masih memiliki pinjaman aktif.', 'danger')
        return redirect(url_for('admin.manage_users'))

    email = user_obj.email
    db.session.delete(user_obj)
    db.session.commit()
    _log(current_user.id, 'USER_DELETED', f'Pengguna dihapus: {email}')
    flash('Pengguna berhasil dihapus.', 'success')
    return redirect(url_for('admin.manage_users'))


@admin.route('/users/<int:uid>/toggle', methods=['POST'])
@login_required
@admin_required
def toggle_user(uid):
    user_obj = User.query.get_or_404(uid)
    if user_obj.id == current_user.id:
        flash('Tidak dapat mengubah status akun sendiri.', 'danger')
        return redirect(url_for('admin.manage_users'))
    user_obj.is_active = not user_obj.is_active
    user_obj.updated_at = datetime.utcnow()
    db.session.commit()
    status_text = 'diaktifkan' if user_obj.is_active else 'dinonaktifkan'
    _log(current_user.id, 'USER_STATUS_CHANGED',
         f'Akun {user_obj.email} {status_text}')
    flash(f'Status pengguna berhasil {status_text}.', 'success')
    return redirect(url_for('admin.manage_users'))


# ================================================================== #
# KELOLA BUKU                                                          #
# ================================================================== #

@admin.route('/books')
@login_required
@admin_required
def manage_books():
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

    books = q.order_by(Book.created_at.desc()).paginate(page=page, per_page=10)
    categories = sorted([r[0] for r in db.session.query(Book.category).distinct().all() if r[0]])
    return render_template('admin/manage_books.html',
                           books=books, search=search,
                           categories=categories, selected_category=category)


def _validate_book_form(form, existing_id=None):
    """Validasi & sanitasi input form buku. Mengembalikan (data_dict, errors)."""
    title = form.get('title', '').strip()[:300]
    author = form.get('author', '').strip()[:200]
    isbn = form.get('isbn', '').strip()[:20]
    publisher = form.get('publisher', '').strip()[:200]
    year_s = form.get('year', '').strip()
    category = form.get('category', '').strip()[:100]
    stock_s = form.get('stock', '1').strip()
    description = form.get('description', '').strip()[:2000]

    errors = []
    if not title:
        errors.append('Judul buku harus diisi.')
    if not author:
        errors.append('Nama penulis harus diisi.')

    year = None
    if year_s:
        try:
            year = int(year_s)
            if year < 1000 or year > datetime.now().year + 1:
                errors.append('Tahun terbit tidak valid.')
        except ValueError:
            errors.append('Tahun harus berupa angka.')

    stock = 1
    try:
        stock = int(stock_s)
        if stock < 0:
            errors.append('Stok tidak boleh negatif.')
    except ValueError:
        errors.append('Stok harus berupa angka.')

    if isbn:
        dup = Book.query.filter_by(isbn=isbn).first()
        if dup and dup.id != existing_id:
            errors.append('ISBN sudah digunakan buku lain.')

    data = dict(title=title, author=author, isbn=isbn or None,
                publisher=publisher, year=year, category=category,
                stock=stock, description=description)
    return data, errors


@admin.route('/books/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_book():
    if request.method == 'POST':
        data, errors = _validate_book_form(request.form)
        if errors:
            for err in errors:
                flash(err, 'danger')
            return render_template('admin/add_edit_book.html', book=None, action='add',
                                   form_data=request.form)
        book = Book(**data, available_stock=data['stock'])
        db.session.add(book)
        db.session.commit()
        _log(current_user.id, 'BOOK_CREATED', f'Buku ditambahkan: {data["title"]}')
        flash('Buku berhasil ditambahkan.', 'success')
        return redirect(url_for('admin.manage_books'))
    return render_template('admin/add_edit_book.html', book=None, action='add', form_data={})


@admin.route('/books/<int:bid>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_book(bid):
    book = Book.query.get_or_404(bid)
    if request.method == 'POST':
        data, errors = _validate_book_form(request.form, existing_id=bid)
        if errors:
            for err in errors:
                flash(err, 'danger')
        else:
            stock_diff = data['stock'] - book.stock
            book.title = data['title']
            book.author = data['author']
            book.isbn = data['isbn']
            book.publisher = data['publisher']
            book.year = data['year']
            book.category = data['category']
            book.stock = data['stock']
            book.available_stock = max(0, book.available_stock + stock_diff)
            book.description = data['description']
            book.updated_at = datetime.utcnow()
            db.session.commit()
            _log(current_user.id, 'BOOK_UPDATED', f'Buku diperbarui: {book.title}')
            flash('Buku berhasil diperbarui.', 'success')
            return redirect(url_for('admin.manage_books'))
    return render_template('admin/add_edit_book.html', book=book, action='edit', form_data={})


@admin.route('/books/<int:bid>/delete', methods=['POST'])
@login_required
@admin_required
def delete_book(bid):
    book = Book.query.get_or_404(bid)
    if Loan.query.filter(Loan.book_id == bid,
                         Loan.status.in_(['active', 'pending', 'overdue'])).count():
        flash('Tidak dapat menghapus buku yang sedang dipinjam.', 'danger')
        return redirect(url_for('admin.manage_books'))
    title = book.title
    db.session.delete(book)
    db.session.commit()
    _log(current_user.id, 'BOOK_DELETED', f'Buku dihapus: {title}')
    flash('Buku berhasil dihapus.', 'success')
    return redirect(url_for('admin.manage_books'))


# ================================================================== #
# KELOLA PEMINJAMAN                                                    #
# ================================================================== #

@admin.route('/loans')
@login_required
@admin_required
def manage_loans():
    _sync_overdue()
    status_f = request.args.get('status', '')
    search = request.args.get('search', '').strip()[:100]
    page = request.args.get('page', 1, type=int)

    q = Loan.query.join(User, Loan.user_id == User.id).join(Book, Loan.book_id == Book.id)
    if status_f:
        q = q.filter(Loan.status == status_f)
    if search:
        q = q.filter(db.or_(
            User.full_name.ilike(f'%{search}%'),
            User.username.ilike(f'%{search}%'),
            Book.title.ilike(f'%{search}%')
        ))

    loans = q.order_by(Loan.created_at.desc()).paginate(page=page, per_page=15)
    return render_template('admin/manage_loans.html',
                           loans=loans, status_filter=status_f, search=search)


@admin.route('/loans/<int:lid>/approve', methods=['POST'])
@login_required
@admin_required
def approve_loan(lid):
    loan = Loan.query.get_or_404(lid)
    if loan.status != 'pending':
        flash('Peminjaman tidak dalam status menunggu.', 'warning')
        return redirect(url_for('admin.manage_loans'))
    if loan.book.available_stock <= 0:
        flash('Stok buku tidak tersedia.', 'danger')
        return redirect(url_for('admin.manage_loans'))

    # Cegah duplikasi transaksi (business logic validation)
    loan.status = 'active'
    loan.loan_date = date.today()
    loan.due_date = date.today() + timedelta(days=14)
    loan.book.available_stock -= 1
    loan.updated_at = datetime.utcnow()
    db.session.commit()
    _log(current_user.id, 'LOAN_APPROVED',
         f'Pinjaman #{lid} disetujui: {loan.borrower.email} - {loan.book.title}')
    flash('Peminjaman disetujui.', 'success')
    return redirect(url_for('admin.manage_loans'))


@admin.route('/loans/<int:lid>/reject', methods=['POST'])
@login_required
@admin_required
def reject_loan(lid):
    loan = Loan.query.get_or_404(lid)
    if loan.status != 'pending':
        flash('Peminjaman tidak dalam status menunggu.', 'warning')
        return redirect(url_for('admin.manage_loans'))

    notes = request.form.get('admin_notes', '').strip()[:500]
    loan.status = 'rejected'
    loan.admin_notes = notes
    loan.updated_at = datetime.utcnow()
    db.session.commit()
    _log(current_user.id, 'LOAN_REJECTED',
         f'Pinjaman #{lid} ditolak: {loan.borrower.email} - {loan.book.title}')
    flash('Peminjaman ditolak.', 'info')
    return redirect(url_for('admin.manage_loans'))


@admin.route('/loans/<int:lid>/return', methods=['POST'])
@login_required
@admin_required
def process_return(lid):
    loan = Loan.query.get_or_404(lid)
    if loan.status not in ('active', 'overdue'):
        flash('Peminjaman tidak dalam status aktif.', 'warning')
        return redirect(url_for('admin.manage_loans'))

    loan.status = 'returned'
    loan.return_date = date.today()
    loan.book.available_stock += 1
    loan.updated_at = datetime.utcnow()
    db.session.commit()
    _log(current_user.id, 'BOOK_RETURNED',
         f'Pengembalian #{lid}: {loan.borrower.email} - {loan.book.title}')
    flash('Pengembalian berhasil diproses.', 'success')
    return redirect(url_for('admin.manage_loans'))


# ================================================================== #
# LOG AKTIVITAS                                                        #
# ================================================================== #

@admin.route('/logs')
@login_required
@admin_required
def view_logs():
    action_f = request.args.get('action', '')
    page = request.args.get('page', 1, type=int)

    q = ActivityLog.query
    if action_f:
        q = q.filter(ActivityLog.action == action_f)

    logs = q.order_by(ActivityLog.timestamp.desc()).paginate(page=page, per_page=25)
    actions = sorted([r[0] for r in db.session.query(ActivityLog.action).distinct().all()])
    return render_template('admin/view_logs.html',
                           logs=logs, action_filter=action_f, actions=actions)


# ================================================================== #
# PROFIL ADMIN                                                         #
# ================================================================== #

@admin.route('/profile', methods=['GET', 'POST'])
@login_required
@admin_required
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

        if new_pwd:
            if not cur_pwd:
                errors.append('Password saat ini harus diisi.')
            elif not current_user.check_password(cur_pwd):
                errors.append('Password saat ini tidak benar.')
                _log(current_user.id, 'PASSWORD_CHANGE_FAILED',
                     'Admin memasukkan password lama yang salah')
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
                _log(current_user.id, 'PASSWORD_CHANGED', 'Password admin diubah')
            db.session.commit()
            _log(current_user.id, 'PROFILE_UPDATED',
                 f'Profil admin {current_user.email} diperbarui')
            flash('Profil berhasil diperbarui.', 'success')

    return render_template('admin/profile.html')
