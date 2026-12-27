import psycopg

from app.db.db import get_db

REQUIRED_TABLES = ('users', 'schema_migrations', 'sessions', 'books', 'shares')


class DuplicateFieldError(ValueError):
    """Нарушение уникальности поля (например, username или email)."""

    def __init__(self, field):
        super().__init__(field)
        self.field = field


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
        cursor.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name IN (%s, %s, %s, %s, %s);",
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

        status.update({
            "seeded": admins_count > 0,
            "admin_exists": admins_count > 0,
            "counts": {
                "users": users_count,
                "admins": admins_count,
                "sessions": sessions_count,
                "books": books_count,
                "shares": shares_count,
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
    cursor.execute(
        "INSERT INTO shares(book_id, giver_id, taker_id, final_date) VALUES (%s, %s, %s, %s) RETURNING id;",
        (book_id, giver_id, taker_id, final_date),
    )
    share_id = cursor.fetchone()[0]
    db.commit()
    cursor.close()
    return share_id


def delete_share(share_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("DELETE FROM shares WHERE id = %s;", (share_id,))
    db.commit()
    cursor.close()
