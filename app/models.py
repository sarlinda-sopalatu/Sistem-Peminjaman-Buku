from datetime import datetime
from flask_login import UserMixin
from app import db, bcrypt, login_manager


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    full_name = db.Column(db.String(200), nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    role = db.Column(db.String(20), default='user', nullable=False)   # 'admin' | 'user'
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    loans = db.relationship('Loan', backref='borrower', lazy='dynamic',
                            foreign_keys='Loan.user_id')
    activity_logs = db.relationship('ActivityLog', backref='actor', lazy='dynamic',
                                    foreign_keys='ActivityLog.user_id')

    def set_password(self, password: str) -> None:
        """Hash password menggunakan bcrypt (tidak menyimpan plain-text)."""
        self.password_hash = bcrypt.generate_password_hash(password).decode('utf-8')

    def check_password(self, password: str) -> bool:
        return bcrypt.check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<User {self.username}>'


class Book(db.Model):
    __tablename__ = 'books'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(300), nullable=False)
    author = db.Column(db.String(200), nullable=False)
    isbn = db.Column(db.String(20), unique=True, nullable=True, index=True)
    publisher = db.Column(db.String(200))
    year = db.Column(db.Integer)
    category = db.Column(db.String(100))
    stock = db.Column(db.Integer, default=1, nullable=False)
    available_stock = db.Column(db.Integer, default=1, nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    loans = db.relationship('Loan', backref='book', lazy='dynamic')

    def __repr__(self):
        return f'<Book {self.title}>'


class Loan(db.Model):
    """
    Status alur:
      pending  → active (disetujui admin)
      pending  → rejected (ditolak admin)
      active   → returned (buku dikembalikan)
      active   → overdue (melewati due_date, auto-update)
      overdue  → returned (buku dikembalikan terlambat)
    """
    __tablename__ = 'loans'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False, index=True)
    loan_date = db.Column(db.Date, nullable=False)
    due_date = db.Column(db.Date, nullable=False)
    return_date = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(20), default='pending', nullable=False, index=True)
    notes = db.Column(db.Text)            # catatan dari peminjam
    admin_notes = db.Column(db.Text)      # catatan dari admin
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<Loan #{self.id} status={self.status}>'


class ActivityLog(db.Model):
    """Security logging — mencatat aktivitas penting di sistem."""
    __tablename__ = 'activity_logs'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    action = db.Column(db.String(100), nullable=False, index=True)
    details = db.Column(db.Text)
    ip_address = db.Column(db.String(45))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    def __repr__(self):
        return f'<ActivityLog {self.action} at {self.timestamp}>'
