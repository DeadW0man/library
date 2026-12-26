from app.db.db import get_db

REQUIRED_TABLES = ('users', 'schema_migrations', 'sessions', 'books', 'shares')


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


def get_user_by_credentials(email, password):
    cursor = get_db().cursor()
    user = cursor.execute(
        "SELECT * FROM users WHERE email = %s AND password = %s;", (email, password)
    ).fetchone()
    cursor.close()
    return user


def create_user(name, email, password):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("INSERT INTO users (name, email, password) VALUES (%s, %s, %s);", (name, email, password))
    db.commit()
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


def create_book(title, author, release_year, owner_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO books(title, author, release_year, owner_id) VALUES (%s, %s, %s, %s);",
        (title, author, release_year, owner_id),
    )
    db.commit()
    cursor.close()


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
