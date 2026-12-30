import psycopg

from app.db.db import get_db

REQUIRED_TABLES = (
    'users', 'schema_migrations', 'sessions', 'books', 'shares',
    'book_requests', 'return_requests',
)


class DuplicateFieldError(ValueError):
    """Нарушение уникальности поля (например, username или email)."""

    def __init__(self, field):
        super().__init__(field)
        self.field = field


class DuplicateRequestError(ValueError):
    """У пользователя уже есть активный запрос на эту книгу."""


class RequestConflictError(ValueError):
    """Запрос уже обработан или книгу сейчас нельзя выдать."""


def _duplicate_field(error):
    constraint = getattr(getattr(error, 'diag', None), 'constraint_name', '') or ''
    if 'username' in constraint:
        return 'username'
    if 'email' in constraint:
        return 'email'
    return 'unknown'


def get_database_status():
    """Проверяет подключение, наличие таблиц и данных администратора."""
    cursor = get_db().cursor()
    try:
        cursor.execute("SELECT current_database();")
        database_name = cursor.fetchone()[0]
        placeholders = ', '.join(['%s'] * len(REQUIRED_TABLES))
        cursor.execute(
            "SELECT table_name FROM information_schema.tables "
            f"WHERE table_schema = 'public' AND table_name IN ({placeholders});",
            REQUIRED_TABLES,
        )
        existing_tables = {row[0] for row in cursor.fetchall()}
        missing_tables = [name for name in REQUIRED_TABLES if name not in existing_tables]
        status = {
            "database": "connected",
            "database_name": database_name,
            "schema_ready": not missing_tables,
            "missing_tables": missing_tables,
        }
        if missing_tables:
            status.update({"seeded": False, "admin_exists": False})
            return status

        cursor.execute("SELECT COUNT(*) FROM users;")
        users_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'admin';")
        admins_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM sessions;")
        sessions_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM books;")
        books_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM shares;")
        shares_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM book_requests;")
        requests_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM return_requests;")
        return_requests_count = cursor.fetchone()[0]

        status.update({
            "seeded": admins_count > 0,
            "admin_exists": admins_count > 0,
            "counts": {
                "users": users_count,
                "admins": admins_count,
                "sessions": sessions_count,
                "books": books_count,
                "shares": shares_count,
                "requests": requests_count,
                "return_requests": return_requests_count,
            },
        })
        return status
    finally:
        cursor.close()


def get_user_by_id(user_id):
    cursor = get_db().cursor()
    user = cursor.execute("SELECT * FROM users WHERE id = %s;", (user_id,)).fetchone()
    cursor.close()
    return user


def get_user_by_email(email):
    cursor = get_db().cursor()
    user = cursor.execute("SELECT * FROM users WHERE email = %s;", (email,)).fetchone()
    cursor.close()
    return user


def get_user_by_username(username):
    cursor = get_db().cursor()
    user = cursor.execute(
        "SELECT * FROM users "
        "WHERE username IS NOT NULL "
        "AND LOWER(LTRIM(username, '@')) = LOWER(LTRIM(%s, '@')) "
        "LIMIT 1;",
        (username,),
    ).fetchone()
    cursor.close()
    return user


def get_user_by_credentials(email, password):
    cursor = get_db().cursor()
    user = cursor.execute(
        "SELECT * FROM users WHERE email = %s AND password = %s;", (email, password)
    ).fetchone()
    cursor.close()
    return user


def create_user(name, email, password, username=None, avatar_url=None):
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "INSERT INTO users (name, email, password, username, avatar_url) "
            "VALUES (%s, %s, %s, %s, %s);",
            (name, email, password, username, avatar_url),
        )
        db.commit()
    except psycopg.errors.UniqueViolation as error:
        db.rollback()
        raise DuplicateFieldError(_duplicate_field(error)) from error
    finally:
        cursor.close()


def update_user_profile(user_id, updates):
    allowed = ('name', 'email', 'username', 'avatar_url')
    items = [(column, value) for column, value in updates.items() if column in allowed]
    if not items:
        return get_user_by_id(user_id)

    assignments = ', '.join(f'{column} = %s' for column, _ in items)
    values = [value for _, value in items]
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            f"UPDATE users SET {assignments} WHERE id = %s RETURNING *;",
            (*values, user_id),
        )
        user = cursor.fetchone()
        db.commit()
        return user
    except psycopg.errors.UniqueViolation as error:
        db.rollback()
        raise DuplicateFieldError(_duplicate_field(error)) from error
    finally:
        cursor.close()


def create_session(user_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("INSERT INTO sessions (user_id) VALUES (%s) RETURNING session_id;", (user_id,))
    session_id = cursor.fetchone()[0]
    db.commit()
    cursor.close()
    return session_id


def get_user_by_session_id(session_id):
    cursor = get_db().cursor()
    user_id_row = cursor.execute(
        "SELECT user_id FROM sessions WHERE session_id = %s;", (session_id,)
    ).fetchone()
    cursor.close()
    if user_id_row is None:
        return None
    return get_user_by_id(user_id_row[0])


def get_all_users():
    cursor = get_db().cursor()
    users = cursor.execute("SELECT * FROM users;").fetchall()
    cursor.close()
    return users


def update_user_password(user_id, password):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE users SET password = %s WHERE id = %s;", (password, user_id))
    db.commit()
    cursor.close()


def update_user_role(user_id, role):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE users SET role = %s WHERE id = %s;", (role, user_id))
    db.commit()
    cursor.close()


def get_book_by_id(book_id):
    cursor = get_db().cursor()
    book = cursor.execute("SELECT * FROM books WHERE id = %s;", (book_id,)).fetchone()
    cursor.close()
    return book


def get_all_books():
    cursor = get_db().cursor()
    books = cursor.execute("SELECT * FROM books;").fetchall()
    cursor.close()
    return books


def create_book(
    title,
    author,
    release_year,
    owner_id,
    cover_url=None,
    pages=None,
    description=None,
    language=None,
    genre=None,
    copies=1,
):
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO books("
        "title, author, release_year, owner_id, cover_url, pages, description, "
        "language, genre, copies"
        ") VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s);",
        (title, author, release_year, owner_id, cover_url, pages, description, language, genre, copies),
    )
    db.commit()
    cursor.close()


def update_book(book_id, updates):
    allowed = (
        'title', 'author', 'release_year', 'cover_url', 'pages',
        'description', 'language', 'genre', 'copies',
    )
    items = [(column, value) for column, value in updates.items() if column in allowed]
    if not items:
        return get_book_by_id(book_id)

    assignments = ', '.join(f'{column} = %s' for column, _ in items)
    values = [value for _, value in items]
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        f"UPDATE books SET {assignments} WHERE id = %s RETURNING *;",
        (*values, book_id),
    )
    book = cursor.fetchone()
    db.commit()
    cursor.close()
    return book


def delete_book(book_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("DELETE FROM books WHERE id = %s;", (book_id,))
    db.commit()
    cursor.close()


def get_share_by_id(share_id):
    cursor = get_db().cursor()
    share = cursor.execute("SELECT * FROM shares WHERE id = %s;", (share_id,)).fetchone()
    cursor.close()
    return share


def get_all_shares():
    cursor = get_db().cursor()
    shares = cursor.execute("SELECT * FROM shares;").fetchall()
    cursor.close()
    return shares


def create_share(book_id, giver_id, taker_id, final_date):
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "INSERT INTO shares(book_id, giver_id, taker_id, final_date) VALUES (%s, %s, %s, %s) RETURNING id;",
            (book_id, giver_id, taker_id, final_date),
        )
        share_id = cursor.fetchone()[0]
        # Если до этого пользователь отправлял запрос на книгу, прямое одобрение
        # владельцем через POST /share закрывает его автоматически.
        cursor.execute(
            "UPDATE book_requests "
            "SET status = 'approved', share_id = %s, updated_at = NOW() "
            "WHERE book_id = %s AND requester_id = %s AND status = 'pending';",
            (share_id, book_id, taker_id),
        )
        db.commit()
        return share_id
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()


def delete_share(share_id):
    """Закрывает передачу книги. Pending-запросы на возврат этой передачи подтверждаются."""
    db = get_db()
    cursor = db.cursor()
    try:
        # Блокируем передачу первой, чтобы не конфликтовать с confirm_return_request.
        share = cursor.execute(
            "SELECT id FROM shares WHERE id = %s FOR UPDATE;", (share_id,)
        ).fetchone()
        if share is None:
            db.rollback()
            return False
        cursor.execute(
            "UPDATE return_requests SET status = 'confirmed', updated_at = NOW() "
            "WHERE share_id = %s AND status = 'pending';",
            (share_id,),
        )
        cursor.execute("DELETE FROM shares WHERE id = %s;", (share_id,))
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()


def count_active_shares(book_id):
    cursor = get_db().cursor()
    count = cursor.execute(
        "SELECT COUNT(*) FROM shares WHERE book_id = %s;", (book_id,)
    ).fetchone()[0]
    cursor.close()
    return count


def get_book_request_by_id(request_id):
    cursor = get_db().cursor()
    request_row = cursor.execute(
        "SELECT * FROM book_requests WHERE id = %s;", (request_id,)
    ).fetchone()
    cursor.close()
    return request_row


def get_book_requests_for_user(user_id, direction=None):
    cursor = get_db().cursor()
    if direction == 'incoming':
        rows = cursor.execute(
            "SELECT * FROM book_requests WHERE owner_id = %s "
            "ORDER BY created_at DESC, id DESC;",
            (user_id,),
        ).fetchall()
    elif direction == 'outgoing':
        rows = cursor.execute(
            "SELECT * FROM book_requests WHERE requester_id = %s "
            "ORDER BY created_at DESC, id DESC;",
            (user_id,),
        ).fetchall()
    else:
        rows = cursor.execute(
            "SELECT * FROM book_requests WHERE owner_id = %s OR requester_id = %s "
            "ORDER BY created_at DESC, id DESC;",
            (user_id, user_id),
        ).fetchall()
    cursor.close()
    return rows


def create_book_request(book_id, requester_id, owner_id, final_date):
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "INSERT INTO book_requests (book_id, requester_id, owner_id, final_date) "
            "VALUES (%s, %s, %s, %s) RETURNING *;",
            (book_id, requester_id, owner_id, final_date),
        )
        request_row = cursor.fetchone()
        db.commit()
        return request_row
    except psycopg.errors.UniqueViolation as error:
        db.rollback()
        raise DuplicateRequestError('Запрос уже отправлен') from error
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()


def update_book_request_status(request_id, status):
    db = get_db()
    cursor = db.cursor()
    try:
        updated = cursor.execute(
            "UPDATE book_requests SET status = %s, updated_at = NOW() "
            "WHERE id = %s AND status = 'pending' RETURNING *;",
            (status, request_id),
        ).fetchone()
        db.commit()
        return updated
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()


def approve_book_request(request_id):
    """Одобряет запрос и создаёт передачу книги в одной транзакции."""
    db = get_db()
    cursor = db.cursor()
    try:
        request_row = cursor.execute(
            "SELECT * FROM book_requests WHERE id = %s FOR UPDATE;", (request_id,)
        ).fetchone()
        if request_row is None:
            db.rollback()
            return None

        if request_row[4] != 'pending':
            db.rollback()
            raise RequestConflictError('Запрос уже обработан')

        book_row = cursor.execute(
            "SELECT * FROM books WHERE id = %s FOR UPDATE;", (request_row[1],)
        ).fetchone()
        if book_row is None:
            db.rollback()
            raise RequestConflictError('Книга больше недоступна')

        copies = book_row[10] if len(book_row) > 10 and book_row[10] is not None else 1
        active_shares = cursor.execute(
            "SELECT COUNT(*) FROM shares WHERE book_id = %s;", (request_row[1],)
        ).fetchone()[0]
        if active_shares >= copies:
            db.rollback()
            raise RequestConflictError('Нет свободных экземпляров книги')

        share_id = cursor.execute(
            "INSERT INTO shares(book_id, giver_id, taker_id, final_date) "
            "VALUES (%s, %s, %s, %s) RETURNING id;",
            (request_row[1], request_row[3], request_row[2], request_row[5]),
        ).fetchone()[0]
        updated = cursor.execute(
            "UPDATE book_requests SET status = 'approved', share_id = %s, updated_at = NOW() "
            "WHERE id = %s RETURNING *;",
            (share_id, request_id),
        ).fetchone()
        db.commit()
        return updated
    except RequestConflictError:
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()


def get_return_request_by_id(request_id):
    cursor = get_db().cursor()
    request_row = cursor.execute(
        "SELECT * FROM return_requests WHERE id = %s;", (request_id,)
    ).fetchone()
    cursor.close()
    return request_row


def get_return_requests_for_user(user_id, direction=None):
    cursor = get_db().cursor()
    if direction == 'incoming':
        rows = cursor.execute(
            "SELECT * FROM return_requests WHERE owner_id = %s "
            "ORDER BY created_at DESC, id DESC;",
            (user_id,),
        ).fetchall()
    elif direction == 'outgoing':
        rows = cursor.execute(
            "SELECT * FROM return_requests WHERE requester_id = %s "
            "ORDER BY created_at DESC, id DESC;",
            (user_id,),
        ).fetchall()
    else:
        rows = cursor.execute(
            "SELECT * FROM return_requests WHERE owner_id = %s OR requester_id = %s "
            "ORDER BY created_at DESC, id DESC;",
            (user_id, user_id),
        ).fetchall()
    cursor.close()
    return rows


def create_return_request(share_id, book_id, requester_id, owner_id):
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "INSERT INTO return_requests (share_id, book_id, requester_id, owner_id) "
            "VALUES (%s, %s, %s, %s) RETURNING *;",
            (share_id, book_id, requester_id, owner_id),
        )
        request_row = cursor.fetchone()
        db.commit()
        return request_row
    except psycopg.errors.UniqueViolation as error:
        db.rollback()
        raise DuplicateRequestError('Запрос на возврат уже отправлен') from error
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()


def update_return_request_status(request_id, status):
    db = get_db()
    cursor = db.cursor()
    try:
        updated = cursor.execute(
            "UPDATE return_requests SET status = %s, updated_at = NOW() "
            "WHERE id = %s AND status = 'pending' RETURNING *;",
            (status, request_id),
        ).fetchone()
        db.commit()
        return updated
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()


def confirm_return_request(request_id):
    """Подтверждает возврат: закрывает передачу и помечает запрос confirmed в одной транзакции."""
    db = get_db()
    cursor = db.cursor()
    try:
        request_row = cursor.execute(
            "SELECT * FROM return_requests WHERE id = %s;", (request_id,)
        ).fetchone()
        if request_row is None:
            db.rollback()
            return None

        share_id = request_row[1]
        if share_id is None:
            db.rollback()
            raise RequestConflictError('Передача уже завершена')

        # Сначала блокируем передачу, затем запрос — тот же порядок, что в delete_share.
        share_row = cursor.execute(
            "SELECT id FROM shares WHERE id = %s FOR UPDATE;", (share_id,)
        ).fetchone()
        if share_row is None:
            db.rollback()
            raise RequestConflictError('Передача уже завершена')

        request_row = cursor.execute(
            "SELECT * FROM return_requests WHERE id = %s FOR UPDATE;", (request_id,)
        ).fetchone()
        if request_row is None:
            db.rollback()
            return None
        if request_row[5] != 'pending':
            db.rollback()
            raise RequestConflictError('Запрос уже обработан')

        cursor.execute("DELETE FROM shares WHERE id = %s;", (share_id,))
        updated = cursor.execute(
            "UPDATE return_requests SET status = 'confirmed', updated_at = NOW() "
            "WHERE id = %s RETURNING *;",
            (request_id,),
        ).fetchone()
        db.commit()
        return updated
    except RequestConflictError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
