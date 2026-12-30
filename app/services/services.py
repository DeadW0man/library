import hmac
import logging

from werkzeug.security import check_password_hash, generate_password_hash

import app.repository.repository as repo
from app.repository.repository import DuplicateFieldError
from app.schemas.schemas import (
    BookRequestResponse,
    BookResponse,
    ReturnRequestResponse,
    ShareResponse,
    UserResponse,
    normalize_username,
)

logger = logging.getLogger(__name__)


def _clean_text(value):
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _row_username(row):
    return row[5] if len(row) > 5 else None


def _row_avatar(row):
    return row[6] if len(row) > 6 else None


def user_row_to_dict(row):
    if not row:
        return None
    role = row[4] if len(row) > 4 else 'user'
    avatar = _row_avatar(row)
    return UserResponse(
        id=row[0],
        name=row[1],
        email=row[2],
        role=role,
        username=_row_username(row),
        avatar=avatar,
        avatar_url=avatar,
    ).model_dump()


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
    cover_url = row[5] if len(row) > 5 else None
    pages = row[6] if len(row) > 6 else None
    description = row[7] if len(row) > 7 else None
    language = row[8] if len(row) > 8 else None
    genre = row[9] if len(row) > 9 else None
    copies = row[10] if len(row) > 10 and row[10] is not None else 1
    return BookResponse(
        id=row[0],
        title=row[1],
        author=row[2],
        release_year=row[3],
        owner_id=row[4],
        cover=cover_url,
        cover_url=cover_url,
        pages=pages,
        description=description,
        language=language,
        genre=genre,
        copies=copies,
    ).model_dump()


def share_row_to_dict(row):
    if not row:
        return None
    return ShareResponse(id=row[0], book_id=row[1], giver_id=row[2], taker_id=row[3], final_date=row[4]).model_dump()


def book_request_row_to_dict(row):
    if not row:
        return None
    return BookRequestResponse(
        id=row[0],
        book_id=row[1],
        requester_id=row[2],
        owner_id=row[3],
        status=row[4],
        final_date=row[5],
        share_id=row[6],
        created_at=row[7],
        updated_at=row[8],
    ).model_dump(mode='json')


def return_request_row_to_dict(row):
    if not row:
        return None
    return ReturnRequestResponse(
        id=row[0],
        share_id=row[1],
        book_id=row[2],
        requester_id=row[3],
        owner_id=row[4],
        status=row[5],
        created_at=row[6],
        updated_at=row[7],
    ).model_dump(mode='json')


def check_database():
    """Возвращает состояние БД для тестовой ручки /_/status (снаружи /api/_/status)."""
    try:
        status = repo.get_database_status()
    except Exception:
        logger.exception("Database health check failed")
        return {"status": "error", "database": "disconnected"}, 503

    ready = status["schema_ready"] and status["seeded"]
    status["status"] = "ok" if ready else "degraded"
    return status, (200 if ready else 503)


def register_user(email, name, password, username=None, avatar_url=None):
    if repo.get_user_by_email(email):
        return "User already exists", 400

    try:
        username = normalize_username(username)
    except ValueError as error:
        return {"message": str(error)}, 400

    if username and repo.get_user_by_username(username):
        return {"message": "Этот юз уже занят"}, 409

    try:
        repo.create_user(
            name,
            email,
            generate_password_hash(password, method='scrypt'),
            username,
            _clean_text(avatar_url),
        )
    except DuplicateFieldError as error:
        if error.field == 'username':
            return {"message": "Этот юз уже занят"}, 409
        return "User already exists", 400
    return "Created", 201


def login_user(email, password):
    user = repo.get_user_by_email(email)
    if not user or not _verify_password(user[3], password):
        return "Доступ запрещен", 403
    if not _is_password_hash(user[3]):
        repo.update_user_password(user[0], generate_password_hash(password, method='scrypt'))
    session_id = repo.create_session(user[0])
    role = user[4] if len(user) > 4 else 'user'
    avatar = _row_avatar(user)
    return {
        "user_id": user[0],
        "session_id": session_id,
        "role": role,
        "name": user[1],
        "email": user[2],
        "username": _row_username(user),
        "avatar": avatar,
        "avatar_url": avatar,
    }, 200


def get_user(user_id):
    user = repo.get_user_by_id(user_id)
    if not user:
        return "User not found", 404
    return user_row_to_dict(user), 200


def get_all_users():
    users = repo.get_all_users()
    return {"users": [user_row_to_dict(u) for u in users]}, 200


def update_user_profile(actor_id, user_id, updates):
    actor = repo.get_user_by_id(actor_id)
    if not actor:
        return "User not found", 404
    actor_role = actor[4] if len(actor) > 4 else 'user'
    if actor_id != user_id and actor_role != 'admin':
        return "Forbidden", 403

    if not repo.get_user_by_id(user_id):
        return "User not found", 404

    prepared = {}
    if 'name' in updates:
        name = _clean_text(updates.get('name'))
        if name is None:
            return {"message": "Имя не может быть пустым"}, 400
        prepared['name'] = name

    if 'email' in updates:
        email = _clean_text(updates.get('email'))
        if email is None:
            return {"message": "Email не может быть пустым"}, 400
        existing = repo.get_user_by_email(email)
        if existing and existing[0] != user_id:
            return {"message": "User already exists"}, 409
        prepared['email'] = email

    if 'username' in updates:
        try:
            username = normalize_username(updates.get('username'))
        except ValueError as error:
            return {"message": str(error)}, 400
        if username is not None:
            existing = repo.get_user_by_username(username)
            if existing and existing[0] != user_id:
                return {"message": "Этот юз уже занят"}, 409
        prepared['username'] = username

    if 'avatar' in updates or 'avatar_url' in updates:
        if 'avatar_url' in updates and updates.get('avatar_url') is not None:
            avatar = updates.get('avatar_url')
        elif 'avatar' in updates:
            avatar = updates.get('avatar')
        else:
            avatar = updates.get('avatar_url')
        prepared['avatar_url'] = _clean_text(avatar)

    try:
        updated = repo.update_user_profile(user_id, prepared)
    except DuplicateFieldError as error:
        if error.field == 'username':
            return {"message": "Этот юз уже занят"}, 409
        return {"message": "User already exists"}, 409
    return user_row_to_dict(updated), 200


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


def add_book(
    owner_id,
    title,
    author,
    release_year,
    cover_url=None,
    pages=None,
    description=None,
    language=None,
    genre=None,
    copies=1,
):
    repo.create_book(
        title,
        author,
        release_year,
        owner_id,
        cover_url=_clean_text(cover_url),
        pages=pages,
        description=_clean_text(description),
        language=_clean_text(language),
        genre=_clean_text(genre),
        copies=1 if copies is None else copies,
    )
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


def update_book(actor_id, book_id, updates):
    actor = repo.get_user_by_id(actor_id)
    if not actor:
        return "User not found", 404
    book = repo.get_book_by_id(book_id)
    if not book:
        return "Book not found", 404
    actor_role = actor[4] if len(actor) > 4 else 'user'
    if book[4] != actor_id and actor_role != 'admin':
        return "You are not an owner of the book", 403

    prepared = {}
    if 'title' in updates:
        title = _clean_text(updates.get('title'))
        if title is None:
            return {"message": "Название книги не может быть пустым"}, 400
        prepared['title'] = title
    if 'author' in updates:
        author = _clean_text(updates.get('author'))
        if author is None:
            return {"message": "Автор книги не может быть пустым"}, 400
        prepared['author'] = author
    if 'release_year' in updates:
        year = updates.get('release_year')
        if year is None:
            return {"message": "Год выпуска не может быть пустым"}, 400
        prepared['release_year'] = year
    if 'cover' in updates or 'cover_url' in updates:
        if 'cover_url' in updates and updates.get('cover_url') is not None:
            cover = updates.get('cover_url')
        elif 'cover' in updates:
            cover = updates.get('cover')
        else:
            cover = updates.get('cover_url')
        prepared['cover_url'] = _clean_text(cover)
    if 'pages' in updates:
        prepared['pages'] = updates.get('pages')
    if 'description' in updates:
        prepared['description'] = _clean_text(updates.get('description'))
    if 'language' in updates:
        prepared['language'] = _clean_text(updates.get('language'))
    if 'genre' in updates:
        prepared['genre'] = _clean_text(updates.get('genre'))
    if 'copies' in updates:
        copies = updates.get('copies')
        if copies is None:
            return {"message": "Количество экземпляров не может быть пустым"}, 400
        prepared['copies'] = copies

    updated = repo.update_book(book_id, prepared)
    return book_row_to_dict(updated), 200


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


def return_book(actor_id, share_id):
    share = repo.get_share_by_id(share_id)
    if not share:
        return "Share not found", 404
    if share[2] == actor_id:
        # Владелец/отдающий может закрыть передачу напрямую (старый сценарий).
        if not repo.delete_share(share_id):
            return "Share not found", 404
        return "Book was returned", 200
    if share[3] == actor_id:
        # Взявший книгу не закрывает передачу сам, а отправляет запрос владельцу.
        return create_return_request(actor_id, share_id)
    return "You are not an owner of the book", 403


def get_all_shares():
    shares = [share_row_to_dict(s) for s in repo.get_all_shares()]
    return {"shares": shares}, 200


def create_book_request(requester_id, book_id, final_date=None):
    book = repo.get_book_by_id(book_id)
    if not book:
        return "Book not found", 404

    owner_id = book[4]
    if owner_id == requester_id:
        return {"message": "Нельзя запросить собственную книгу"}, 400

    if not repo.get_user_by_id(owner_id):
        return "User not found", 404

    copies = book[10] if len(book) > 10 and book[10] is not None else 1
    if copies <= 0 or repo.count_active_shares(book_id) >= copies:
        return {"message": "Нет свободных экземпляров книги"}, 409

    try:
        created = repo.create_book_request(
            book_id,
            requester_id,
            owner_id,
            _clean_text(final_date),
        )
    except repo.DuplicateRequestError:
        return {"message": "Запрос уже отправлен"}, 409
    return book_request_row_to_dict(created), 201


def get_book_requests(user_id, direction=None):
    if direction in ('', 'all'):
        direction = None
    if direction not in (None, 'incoming', 'outgoing'):
        return {"message": "Параметр direction должен быть incoming или outgoing"}, 400
    requests = repo.get_book_requests_for_user(user_id, direction)
    return {"requests": [book_request_row_to_dict(r) for r in requests]}, 200


def respond_to_book_request(actor_id, request_id, new_status):
    request_row = repo.get_book_request_by_id(request_id)
    if not request_row:
        return "Request not found", 404

    requester_id = request_row[2]
    owner_id = request_row[3]
    current_status = request_row[4]

    if new_status in ('approved', 'rejected'):
        if actor_id != owner_id:
            return {"message": "Только владелец книги может ответить на запрос"}, 403
    else:  # cancelled
        if actor_id != requester_id:
            return {"message": "Отменить запрос может только его автор"}, 403

    if current_status != 'pending':
        return {"message": "Запрос уже обработан"}, 409

    if new_status == 'approved':
        try:
            updated = repo.approve_book_request(request_id)
        except repo.RequestConflictError as error:
            return {"message": str(error)}, 409
        if updated is None:
            return "Request not found", 404
        return book_request_row_to_dict(updated), 200

    updated = repo.update_book_request_status(request_id, new_status)
    if updated is None:
        return {"message": "Запрос уже обработан"}, 409
    return book_request_row_to_dict(updated), 200


def create_return_request(requester_id, share_id):
    share = repo.get_share_by_id(share_id)
    if not share:
        return "Share not found", 404
    if share[3] != requester_id:
        return {"message": "Запросить возврат может только пользователь, взявший книгу"}, 403

    try:
        created = repo.create_return_request(share_id, share[1], requester_id, share[2])
    except repo.DuplicateRequestError:
        return {"message": "Запрос на возврат уже отправлен"}, 409
    return return_request_row_to_dict(created), 201


def get_return_requests(user_id, direction=None):
    if direction in ('', 'all'):
        direction = None
    if direction not in (None, 'incoming', 'outgoing'):
        return {"message": "Параметр direction должен быть incoming или outgoing"}, 400
    requests = repo.get_return_requests_for_user(user_id, direction)
    return {"requests": [return_request_row_to_dict(r) for r in requests]}, 200


def respond_to_return_request(actor_id, request_id, new_status):
    request_row = repo.get_return_request_by_id(request_id)
    if not request_row:
        return "Request not found", 404

    requester_id = request_row[3]
    owner_id = request_row[4]
    current_status = request_row[5]

    if new_status in ('confirmed', 'rejected'):
        if actor_id != owner_id:
            return {"message": "Только владелец книги может подтвердить или отклонить возврат"}, 403
    else:  # cancelled
        if actor_id != requester_id:
            return {"message": "Отменить запрос на возврат может только его автор"}, 403

    if current_status != 'pending':
        return {"message": "Запрос уже обработан"}, 409

    if new_status == 'confirmed':
        try:
            updated = repo.confirm_return_request(request_id)
        except repo.RequestConflictError as error:
            return {"message": str(error)}, 409
        if updated is None:
            return "Request not found", 404
        return return_request_row_to_dict(updated), 200

    updated = repo.update_return_request_status(request_id, new_status)
    if updated is None:
        return {"message": "Запрос уже обработан"}, 409
    return return_request_row_to_dict(updated), 200
