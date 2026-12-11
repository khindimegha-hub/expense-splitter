from flask import Flask
from flask_cors import CORS
from flask_migrate import Migrate

from app.config import Config
from app.errors import register_error_handlers
from app.models import db

migrate = Migrate()


def create_app(config_overrides=None):
    """
    App factory. `config_overrides` lets tests inject their own database URL
    BEFORE the database engine is created (setting it afterwards has no effect).

    The schema is owned by Alembic migrations (`flask db upgrade`), not create_all().
    """
    app = Flask(__name__)
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    # Refuse to start in production with the public, well-known development key:
    # anyone could forge login tokens with it.
    if (
        app.config['APP_ENV'] == 'production'
        and not app.config.get('TESTING')
        and app.config['SECRET_KEY'] == Config.DEV_SECRET_KEY
    ):
        raise RuntimeError('SECRET_KEY must be set when APP_ENV=production')

    db.init_app(app)
    migrate.init_app(app, db)
    CORS(
        app,
        origins=app.config['CORS_ORIGINS'],
        allow_headers=['Content-Type', 'Authorization'],
    )
    register_error_handlers(app)

    from app.auth_routes import auth
    from app.openapi import docs
    from app.routes import api
    app.register_blueprint(api, url_prefix='/api')
    app.register_blueprint(auth, url_prefix='/api/auth')
    app.register_blueprint(docs, url_prefix='/api')

    return app
