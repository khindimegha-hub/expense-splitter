from flask import Blueprint, g, jsonify
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.auth import create_access_token, login_required
from app.models import User, db
from app.validation import clean_email, clean_password, clean_text, get_json_object

auth = Blueprint('auth', __name__)

# Verified against when the email is unknown, so "no such user" and "wrong password"
# take about the same time and cannot be told apart by timing.
_DUMMY_HASH = generate_password_hash('not-a-real-password')


@auth.route('/register', methods=['POST'])
def register():
    """{ "email": "a@b.com", "password": "at-least-8-chars", "name": "Asha" }"""
    data = get_json_object()
    email = clean_email(data.get('email'))
    password = clean_password(data.get('password'))
    name = clean_text(data.get('name'), 'name', 100)

    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'an account with this email already exists'}), 409

    user = User(email=email, name=name, password_hash=generate_password_hash(password))
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:  # two simultaneous sign-ups with the same email
        db.session.rollback()
        return jsonify({'error': 'an account with this email already exists'}), 409

    return jsonify({'user': user.to_dict(), 'token': create_access_token(user)}), 201


@auth.route('/login', methods=['POST'])
def login():
    """{ "email": "a@b.com", "password": "..." }  ->  { "user": {...}, "token": "..." }"""
    data = get_json_object()
    email = clean_email(data.get('email'))
    password = data.get('password')
    if not isinstance(password, str):
        password = ''

    user = User.query.filter_by(email=email).first()
    password_ok = check_password_hash(user.password_hash if user else _DUMMY_HASH, password)
    if not user or not password_ok:
        return jsonify({'error': 'invalid email or password'}), 401

    return jsonify({'user': user.to_dict(), 'token': create_access_token(user)})


@auth.route('/me', methods=['GET'])
@login_required
def me():
    return jsonify(g.current_user.to_dict())
