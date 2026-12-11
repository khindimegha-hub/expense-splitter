import os

from dotenv import load_dotenv

load_dotenv()


def _database_url():
    """Read DATABASE_URL. Render/Heroku give 'postgres://', SQLAlchemy needs 'postgresql://'."""
    url = os.environ.get('DATABASE_URL') or 'sqlite:///expense_splitter.db'
    if url.startswith('postgres://'):
        url = 'postgresql://' + url[len('postgres://'):]
    return url


class Config:
    DEV_SECRET_KEY = 'dev-only-insecure-secret-key-change-me-0123456789'

    APP_ENV = os.environ.get('APP_ENV', 'development')  # set to "production" on Render
    SECRET_KEY = os.environ.get('SECRET_KEY') or DEV_SECRET_KEY  # signs JWTs
    JWT_EXPIRES_HOURS = int(os.environ.get('JWT_EXPIRES_HOURS', '24'))

    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 1_000_000  # reject request bodies over ~1 MB

    # Comma-separated list of browser origins allowed to call the API.
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.environ.get(
            'CORS_ORIGINS',
            'https://khindimegha-hub.github.io,http://127.0.0.1:5500,http://localhost:5500',
        ).split(',')
        if origin.strip()
    ]
