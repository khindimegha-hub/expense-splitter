from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app import create_app
from app.models import User, db

SECRET = 'test-secret-key-at-least-32-bytes-long-0123'  # matches the `app` fixture in conftest.py


def register(client, email='carol@example.com', password='password123', name='Carol'):
    return client.post('/api/auth/register', json={'email': email, 'password': password, 'name': name})


def token_for(user_id, secret=SECRET, expires_in=timedelta(hours=1), **extra):
    now = datetime.now(timezone.utc)
    payload = {'sub': str(user_id), 'iat': now, 'exp': now + expires_in, **extra}
    return jwt.encode(payload, secret, algorithm='HS256')


def get_me(anon_client, token):
    return anon_client.get('/api/auth/me', headers={'Authorization': f'Bearer {token}'})


# ---------- register ----------

def test_register_returns_user_and_token(anon_client):
    response = register(anon_client)
    assert response.status_code == 201
    body = response.get_json()
    assert body['user']['email'] == 'carol@example.com'
    assert body['user']['name'] == 'Carol'
    assert body['token']
    assert 'password' not in body['user'] and 'password_hash' not in body['user']


def test_register_normalises_email(anon_client):
    body = register(anon_client, email='  Carol@Example.COM ').get_json()
    assert body['user']['email'] == 'carol@example.com'


def test_password_is_stored_hashed_never_in_plain_text(anon_client, app):
    register(anon_client, password='my-secret-password')
    stored = User.query.filter_by(email='carol@example.com').one().password_hash
    assert stored != 'my-secret-password'
    assert 'my-secret-password' not in stored


def test_register_duplicate_email_is_409_case_insensitive(anon_client):
    assert register(anon_client).status_code == 201
    assert register(anon_client, email='CAROL@example.com').status_code == 409


@pytest.mark.parametrize('payload', [
    {'email': 'nope', 'password': 'password123', 'name': 'X'},
    {'email': 'a@b', 'password': 'password123', 'name': 'X'},
    {'email': '', 'password': 'password123', 'name': 'X'},
    {'email': 'a@b.com', 'password': 'short', 'name': 'X'},
    {'email': 'a@b.com', 'password': 'x' * 129, 'name': 'X'},
    {'email': 'a@b.com', 'password': 12345678, 'name': 'X'},
    {'email': 'a@b.com', 'password': 'password123', 'name': '   '},
    {'email': 'a@b.com', 'password': 'password123'},
    {'password': 'password123', 'name': 'X'},
    {},
])
def test_register_rejects_bad_input(anon_client, payload):
    response = anon_client.post('/api/auth/register', json=payload)
    assert response.status_code == 400
    assert 'error' in response.get_json()


# ---------- login ----------

def test_login_success(anon_client):
    register(anon_client)
    response = anon_client.post('/api/auth/login', json={'email': 'carol@example.com', 'password': 'password123'})
    assert response.status_code == 200
    assert response.get_json()['token']


def test_login_wrong_password_and_unknown_email_look_identical(anon_client):
    register(anon_client)
    wrong_password = anon_client.post('/api/auth/login', json={'email': 'carol@example.com', 'password': 'wrong-password'})
    unknown_email = anon_client.post('/api/auth/login', json={'email': 'ghost@example.com', 'password': 'password123'})
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.get_json() == unknown_email.get_json()


@pytest.mark.parametrize('password', [None, 123, ['x'], ''])
def test_login_with_non_string_password_is_401_not_500(anon_client, password):
    register(anon_client)
    response = anon_client.post('/api/auth/login', json={'email': 'carol@example.com', 'password': password})
    assert response.status_code == 401


# ---------- tokens ----------

def test_me_with_valid_token(anon_client):
    body = register(anon_client).get_json()
    response = get_me(anon_client, body['token'])
    assert response.status_code == 200
    assert response.get_json()['email'] == 'carol@example.com'


def test_me_without_token_is_401(anon_client):
    response = anon_client.get('/api/auth/me')
    assert response.status_code == 401
    assert response.headers['WWW-Authenticate'] == 'Bearer'


@pytest.mark.parametrize('header', ['', 'Bearer', 'Bearer ', 'Basic abc', 'abc', 'Token abc'])
def test_malformed_authorization_header_is_401(anon_client, header):
    assert anon_client.get('/api/auth/me', headers={'Authorization': header}).status_code == 401


def test_garbage_token_is_401(anon_client):
    assert get_me(anon_client, 'not.a.jwt').status_code == 401


def test_expired_token_is_401(anon_client):
    user_id = register(anon_client).get_json()['user']['id']
    response = get_me(anon_client, token_for(user_id, expires_in=timedelta(seconds=-5)))
    assert response.status_code == 401
    assert 'expired' in response.get_json()['error']


def test_token_signed_with_wrong_secret_is_401(anon_client):
    user_id = register(anon_client).get_json()['user']['id']
    assert get_me(anon_client, token_for(user_id, secret='some-other-secret-key-that-is-long-enough-123456')).status_code == 401


def test_unsigned_alg_none_token_is_rejected(anon_client):
    """Classic JWT attack: a token claiming it needs no signature must not be accepted."""
    user_id = register(anon_client).get_json()['user']['id']
    forged = jwt.encode({'sub': str(user_id), 'exp': datetime.now(timezone.utc) + timedelta(hours=1)}, None, algorithm='none')
    assert get_me(anon_client, forged).status_code == 401


def test_token_without_expiry_is_rejected(anon_client):
    user_id = register(anon_client).get_json()['user']['id']
    no_exp = jwt.encode({'sub': str(user_id)}, SECRET, algorithm='HS256')
    assert get_me(anon_client, no_exp).status_code == 401


def test_token_for_deleted_user_is_401(anon_client, app):
    body = register(anon_client).get_json()
    db.session.delete(db.session.get(User, body['user']['id']))
    db.session.commit()
    assert get_me(anon_client, body['token']).status_code == 401


# ---------- everything except register/login/health needs a token ----------

PROTECTED = [
    ('get', '/api/groups'),
    ('post', '/api/groups'),
    ('get', '/api/groups/1'),
    ('delete', '/api/groups/1'),
    ('get', '/api/groups/1/members'),
    ('post', '/api/groups/1/members'),
    ('delete', '/api/members/1'),
    ('get', '/api/groups/1/expenses'),
    ('post', '/api/groups/1/expenses'),
    ('get', '/api/groups/1/expenses/by-member/1'),
    ('put', '/api/expenses/1'),
    ('delete', '/api/expenses/1'),
    ('get', '/api/groups/1/balances'),
    ('get', '/api/groups/1/settlements'),
    ('get', '/api/auth/me'),
]


@pytest.mark.parametrize('method, path', PROTECTED)
def test_protected_endpoints_require_login(anon_client, method, path):
    response = getattr(anon_client, method)(path, json={})
    assert response.status_code == 401


def test_health_is_public(anon_client):
    assert anon_client.get('/api/health').status_code == 200


# ---------- configuration safety ----------

def test_production_refuses_to_start_with_default_secret(monkeypatch):
    with pytest.raises(RuntimeError, match='SECRET_KEY'):
        create_app({'APP_ENV': 'production', 'SQLALCHEMY_DATABASE_URI': 'sqlite:///:memory:'})


def test_production_starts_with_a_real_secret():
    app = create_app({
        'APP_ENV': 'production',
        'SECRET_KEY': 'a-long-random-production-secret-value',
        'SQLALCHEMY_DATABASE_URI': 'sqlite:///:memory:',
    })
    assert app is not None
