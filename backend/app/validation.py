"""Centralised request validation.

Every route calls these helpers instead of poking at raw request data, so a bad
payload (wrong type, blank string, NaN, duplicate ids...) always produces a clean
400 response and never a 500.
"""
import re
from decimal import Decimal, InvalidOperation

from flask import request

# Upper bound for a single expense: Rs 1 crore. Keeps values far away from overflow.
MAX_AMOUNT_PAISE = 10_000_000 * 100
MAX_SPLIT_MEMBERS = 100
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128  # also stops people sending megabytes to the password hasher
EMAIL_PATTERN = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


class ValidationError(Exception):
    """Raised for any invalid client input. Turned into a 400 JSON response."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


def get_json_object():
    """Return the request body as a dict, or raise ValidationError."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError('request body must be a JSON object')
    return data


def clean_text(value, field, max_length):
    """Required string: trimmed, not blank, not too long."""
    if value is None:
        raise ValidationError(f'{field} is required')
    if not isinstance(value, str):
        raise ValidationError(f'{field} must be a string')
    value = value.strip()
    if not value:
        raise ValidationError(f'{field} cannot be blank')
    if len(value) > max_length:
        raise ValidationError(f'{field} must be at most {max_length} characters')
    return value


def parse_amount_paise(value, field='amount'):
    """
    Convert a rupee amount (number or numeric string) into integer paise.

    Rejects: missing, booleans, non-numbers, NaN/Infinity, more than 2 decimal
    places, zero/negative, and anything above MAX_AMOUNT_PAISE.
    Uses Decimal (never float arithmetic) so 19.99 becomes exactly 1999 paise.
    """
    if value is None:
        raise ValidationError(f'{field} is required')
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValidationError(f'{field} must be a number')

    try:
        rupees = Decimal(str(value).strip())
    except InvalidOperation:
        raise ValidationError(f'{field} must be a number')

    if not rupees.is_finite():
        raise ValidationError(f'{field} must be a finite number')

    paise = rupees * 100
    if paise != paise.to_integral_value():
        raise ValidationError(f'{field} cannot have more than 2 decimal places')
    if paise <= 0:
        raise ValidationError(f'{field} must be positive')
    if paise > MAX_AMOUNT_PAISE:
        raise ValidationError(f'{field} is too large')
    return int(paise)


def parse_id(value, field):
    """A positive integer id. Booleans and strings are rejected."""
    if value is None:
        raise ValidationError(f'{field} is required')
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValidationError(f'{field} must be a positive integer')
    return value


def parse_id_list(value, field):
    """A non-empty list of positive integer ids with NO duplicates."""
    if value is None:
        raise ValidationError(f'{field} is required')
    if not isinstance(value, list):
        raise ValidationError(f'{field} must be a list')
    if not value:
        raise ValidationError(f'{field} cannot be empty')
    if len(value) > MAX_SPLIT_MEMBERS:
        raise ValidationError(f'{field} can have at most {MAX_SPLIT_MEMBERS} entries')

    ids = [parse_id(item, f'{field} entry') for item in value]

    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValidationError(f'{field} contains duplicate ids: {duplicates}')
    return ids


def clean_email(value, field='email'):
    """Trimmed, lowercased, basic shape check (name@domain.tld)."""
    email = clean_text(value, field, 255).lower()
    if not EMAIL_PATTERN.match(email):
        raise ValidationError(f'{field} is not a valid email address')
    return email


def clean_password(value, field='password'):
    """Length-checked only: passwords are never trimmed or altered."""
    if value is None:
        raise ValidationError(f'{field} is required')
    if not isinstance(value, str):
        raise ValidationError(f'{field} must be a string')
    if len(value) < MIN_PASSWORD_LENGTH:
        raise ValidationError(f'{field} must be at least {MIN_PASSWORD_LENGTH} characters')
    if len(value) > MAX_PASSWORD_LENGTH:
        raise ValidationError(f'{field} must be at most {MAX_PASSWORD_LENGTH} characters')
    return value
