import hmac
import logging

from werkzeug.security import check_password_hash, generate_password_hash

import app.repository.repository as repo
from app.schemas.schemas import BookResponse, ShareResponse, UserResponse

logger = logging.getLogger(__name__)


def user_row_to_dict(row):
    if not row:
        return None
    role = row[4] if len(row) > 4 else 'user'
    return UserResponse(id=row[0], name=row[1], email=row[2], role=role).model_dump()


def _is_password_hash(value):
    return value.startswith(('scrypt:', 'pbkdf2:'))


def _verify_password(stored, password):
    if _is_password_hash(stored):
        try:
            return check_password_hash(stored, password)
        except ValueError:
            return False
    # Старые аккаунты могли сохранить пароль открытым текстом
    return hmac.compare_digest(stored, password)


def book_row_to_dict(row):
    if not row:
        return None
    return BookResponse(id=row[0], title=row[1], author=row[2], release_year=row[3], owner_id=row[4]).model_dump()


def share_row_to_dict(row):
    if not row:
        return None
    return ShareResponse(id=row[0], book_id=row[1], giver_id=row[2], taker_id=row[3], final_date=row[4]).model_dump()


def check_database():
    """Возвращает состояние БД для тестовой ручки /api/_/status."""
    try:
        status = repo.get_database_status()
    except Exception:
        logger.exception("Database health check failed")
        return {"status": "error", "database": "disconnected"}, 503

    ready = status["schema_ready"] and status["seeded"]
    status["status"] = "ok" if ready else "degraded"
    return status, (200 if ready else 503)


def register_user(email, name, password):
    if repo.get_user_by_email(email):
        return "User already exists", 400
    repo.create_user(name, email, generate_password_hash(password, method='scrypt'))
    return "Created", 201


def login_user(email, password):
    user = repo.get_user_by_email(email)
    if not user or not _verify_password(user[3], password):
        return "Доступ запрещен", 403
    if not _is_password_hash(user[3]):
        repo.update_user_password(user[0], generate_password_hash(password, method='scrypt'))
    session_id = repo.create_session(user[0])
    role = user[4] if len(user) > 4 else 'user'
    return {"user_id": user[0], "session_id": session_id, "role": role}, 200


def get_user(user_id):
    user = repo.get_user_by_id(user_id)
    if not user:
        return "User not found", 404
    return user_row_to_dict(user), 200


def get_all_users():
    users = repo.get_all_users()
    return {"users": [user_row_to_dict(u) for u in users]}, 200


def update_user_role(actor_id, user_id, role):
    actor = repo.get_user_by_id(actor_id)
    if not actor:
        return "User not found", 404
    actor_role = actor[4] if len(actor) > 4 else 'user'
    if actor_role != 'admin':
        return "Forbidden", 403
    if not repo.get_user_by_id(user_id):
        return "User not found", 404

    repo.update_user_role(user_id, role)
    return {"user_id": user_id, "role": role}, 200


def add_book(owner_id, title, author, release_year):
    repo.create_book(title, author, release_year, owner_id)
    return "Created", 201


def get_all_books():
    books = [book_row_to_dict(b) for b in repo.get_all_books()]
    # старый фронт читает json.book, новый — json.books; отдаём оба ключа
    return {"book": books, "books": books}, 200


def get_book(book_id):
    book = repo.get_book_by_id(book_id)
    if not book:
        return "Book not found", 404
    return book_row_to_dict(book), 200


def delete_book(book_id):
    repo.delete_book(book_id)
    return "The book was removed", 200


def share_book(giver_id, book_id, taker_id, final_date):
    if not repo.get_user_by_id(taker_id):
        return "Taker not found", 404
    book = repo.get_book_by_id(book_id)
    if not book:
        return "Book not found", 404
    if book[4] != giver_id:
        return "You are not an owner of the book", 403

    share_id = repo.create_share(book_id, giver_id, taker_id, final_date)
    return {"share_id": share_id}, 200


def return_book(giver_id, share_id):
    share = repo.get_share_by_id(share_id)
    if not share:
        return "Share not found", 404
    if share[2] != giver_id:
        return "You are not an owner of the book", 403

    repo.delete_share(share_id)
    return "Book was returned", 200


def get_all_shares():
    shares = repo.get_all_shares()
    return {"shares": [share_row_to_dict(s) for s in shares]}, 200
