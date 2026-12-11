from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import MetaData

from app.money import paise_to_rupees

# Predictable constraint names keep Alembic migrations reproducible, and let
# SQLite "batch" migrations refer to constraints by name.
NAMING_CONVENTION = {
    'ix': 'ix_%(column_0_label)s',
    'uq': 'uq_%(table_name)s_%(column_0_name)s',
    'ck': 'ck_%(table_name)s_%(constraint_name)s',
    'fk': 'fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s',
    'pk': 'pk_%(table_name)s',
}

db = SQLAlchemy(metadata=MetaData(naming_convention=NAMING_CONVENTION))


def utcnow():
    """Naive UTC timestamp (datetime.utcnow() is deprecated)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), nullable=False, unique=True)  # always stored lowercase
    name = db.Column(db.String(100), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)  # never the plain password
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    def to_dict(self):
        return {'id': self.id, 'email': self.email, 'name': self.name}


class Group(db.Model):
    __tablename__ = 'groups'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    # Nullable so groups created before auth existed still load (nobody can open them).
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    members = db.relationship('Member', backref='group', cascade='all, delete-orphan')
    expenses = db.relationship('Expense', backref='group', cascade='all, delete-orphan')

    def to_dict(self, current_user_id=None):
        return {
            'id': self.id,
            'name': self.name,
            'owner_id': self.owner_id,
            'is_owner': current_user_id is not None and self.owner_id == current_user_id,
            'created_at': self.created_at.isoformat(),
            'member_count': len(self.members),
        }


class Member(db.Model):
    """
    A person in a group's expense list. `user_id` is OPTIONAL: it links the member to
    a registered account, which is what lets that account see the group. Members
    without a user_id (e.g. a friend who never signed up) still work for splitting.
    """
    __tablename__ = 'members'
    __table_args__ = (
        db.UniqueConstraint('group_id', 'user_id', name='uq_members_group_user'),
    )
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('groups.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'group_id': self.group_id,
            'user_id': self.user_id,
        }


class Expense(db.Model):
    """`amount_paise` is the source of truth. 1 rupee = 100 paise, always an integer."""
    __tablename__ = 'expenses'
    __table_args__ = (
        db.CheckConstraint('amount_paise > 0', name='amount_positive'),
    )
    id = db.Column(db.Integer, primary_key=True)
    description = db.Column(db.String(200), nullable=False)
    amount_paise = db.Column(db.BigInteger, nullable=False)
    paid_by_id = db.Column(db.Integer, db.ForeignKey('members.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('groups.id'), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    paid_by = db.relationship('Member', foreign_keys=[paid_by_id])
    splits = db.relationship('ExpenseSplit', backref='expense', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'description': self.description,
            'amount': paise_to_rupees(self.amount_paise),
            'amount_paise': self.amount_paise,
            'paid_by': self.paid_by.name,
            'paid_by_id': self.paid_by_id,
            'group_id': self.group_id,
            'created_at': self.created_at.isoformat(),
            'splits': [s.to_dict() for s in self.splits],
        }


class ExpenseSplit(db.Model):
    """Who owes what share of a given expense (integer paise)."""
    __tablename__ = 'expense_splits'
    __table_args__ = (
        db.CheckConstraint('share_paise >= 0', name='share_non_negative'),
        # One row per (expense, member): the database itself refuses duplicates.
        db.UniqueConstraint('expense_id', 'member_id', name='uq_expense_splits_expense_member'),
    )
    id = db.Column(db.Integer, primary_key=True)
    expense_id = db.Column(db.Integer, db.ForeignKey('expenses.id'), nullable=False, index=True)
    member_id = db.Column(db.Integer, db.ForeignKey('members.id'), nullable=False, index=True)
    share_paise = db.Column(db.BigInteger, nullable=False)

    member = db.relationship('Member', foreign_keys=[member_id])

    def to_dict(self):
        return {
            'member_id': self.member_id,
            'member_name': self.member.name,
            'share_amount': paise_to_rupees(self.share_paise),
            'share_paise': self.share_paise,
        }
