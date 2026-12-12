"""Authentication (who are you?) and authorization (what may you touch?)."""
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import abort, current_app, g, jsonify, request

from app.models import Expense, Group, Member, User, db

JWT_ALGORITHM = 'HS256'


def create_access_token(user):
    """Signed token that proves "this request is from user X" until it expires."""
    now = datetime.now(timezone.utc)
    payload = {
        'sub': str(user.id),  # the JWT spec says "sub" is a string
        'iat': now,
        'exp': now + timedelta(hours=current_app.config['JWT_EXPIRES_HOURS']),
    }
    return jwt.encode(payload, current_app.config['SECRET_KEY'], algorithm=JWT_ALGORITHM)


def _unauthorized(message):
    response = jsonify({'error': message})
    response.status_code = 401
    response.headers['WWW-Authenticate'] = 'Bearer'
    return response


def login_required(view):
    """Decorator: require `Authorization: Bearer <token>`; exposes the user as g.current_user."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        scheme, _, token = request.headers.get('Authorization', '').partition(' ')
        if scheme.lower() != 'bearer' or not token.strip():
            return _unauthorized('authentication required')

        try:
            payload = jwt.decode(
                token.strip(),
                current_app.config['SECRET_KEY'],
                algorithms=[JWT_ALGORITHM],  # never trust the algorithm named inside the token
                options={'require': ['exp', 'sub']},
            )
            user_id = int(payload['sub'])
        except jwt.ExpiredSignatureError:
            return _unauthorized('token expired, please log in again')
        except (jwt.InvalidTokenError, ValueError):
            return _unauthorized('invalid token')

        user = db.session.get(User, user_id)
        if user is None:
            return _unauthorized('invalid token')

        g.current_user = user
        return view(*args, **kwargs)
    return wrapper


# ---------- group-level authorization ----------

def user_can_access_group(user, group):
    """A user may use a group if they own it or are linked to one of its members."""
    if group.owner_id == user.id:
        return True
    return Member.query.filter_by(group_id=group.id, user_id=user.id).first() is not None


def get_group_or_404(group_id):
    """
    Load a group the current user may access. Groups the user is NOT part of
    answer 404 (not 403), so strangers cannot even tell whether a group id exists.
    """
    group = db.get_or_404(Group, group_id)
    if not user_can_access_group(g.current_user, group):
        abort(404)
    return group


def get_member_or_404(member_id):
    member = db.get_or_404(Member, member_id)
    get_group_or_404(member.group_id)
    return member


def get_expense_or_404(expense_id):
    expense = db.get_or_404(Expense, expense_id)
    get_group_or_404(expense.group_id)
    return expense
