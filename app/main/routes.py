from flask import render_template, redirect, url_for
from flask_login import current_user
from app.models import Book, Loan
from app.main import main


@main.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(
            url_for('admin.dashboard') if current_user.role == 'admin'
            else url_for('user.dashboard')
        )

    total_books = Book.query.count()
    available_books = Book.query.filter(Book.available_stock > 0).count()
    total_returned = Loan.query.filter_by(status='returned').count()
    featured = Book.query.filter(Book.available_stock > 0)\
        .order_by(Book.created_at.desc()).limit(6).all()

    return render_template('index.html',
                           total_books=total_books,
                           available_books=available_books,
                           total_returned=total_returned,
                           featured=featured)
