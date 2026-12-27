from os import getenv
from flask import Flask
from app.api.http import api_bp
from app.db.db import close_db, prepare_tables

solaris_app = Flask('solaris')
solaris_app.register_blueprint(api_bp)
solaris_app.teardown_appcontext(close_db)


def run_app() -> None:
    port = int(getenv('PORT') or getenv('SOLARIS_PORT') or '3000')
    debug = (getenv('SOLARIS_DEBUG') or getenv('FLASK_DEBUG') or '0').lower() in ('1', 'true', 'yes', 'on')
    solaris_app.run(
        host=getenv('SOLARIS_HOST', '0.0.0.0'),
        port=port,
        debug=debug,
    )


if __name__ == '__main__':
    with solaris_app.app_context():
        try:
            prepare_tables()
        except Exception:
            # Приложение должно подняться, чтобы /api/_/status мог показать ошибку БД.
            solaris_app.logger.exception(
                "Не удалось подключиться к БД или подготовить таблицы при запуске"
            )
    run_app()
