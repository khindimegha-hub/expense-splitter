import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pytest

from app import create_app
from app.models import db

PASSWORD = 'password123'


@pytest.fixture
def app():
    """
    A fresh app + empty database for every test.

    Defaults to an in-memory SQLite database. Set TEST_DATABASE_URL to run the
    whole suite against PostgreSQL instead, e.g.
        TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/test pytest
    """
    app = create_app({
        'SQLALCHEMY_DATABASE_URI': os.environ.get('TEST_DATABASE_URL', 'sqlite:///:memory:'),
        'SECRET_KEY': 'test-secret-key-at-least-32-bytes-long-0123',
        'TESTING': True,
    })
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


def make_logged_in_client(app, email, name):
    """A test client that is registered as `email` and sends its token on every request."""
    client = app.test_client()
    response = client.post('/api/auth/register', json={
        'email': email, 'password': PASSWORD, 'name': name,
    })
    assert response.status_code == 201, response.get_json()
    client.environ_base['HTTP_AUTHORIZATION'] = f"Bearer {response.get_json()['token']}"
    return client


@pytest.fixture
def anon_client(app):
    """Not logged in."""
    return app.test_client()


@pytest.fixture
def client(app):
    """Logged in as Alice. Most tests use this one."""
    return make_logged_in_client(app, 'alice@example.com', 'Alice')


@pytest.fixture
def other_client(app):
    """Logged in as Bob - a different user who must NOT see Alice's groups."""
    return make_logged_in_client(app, 'bob@example.com', 'Bob')
