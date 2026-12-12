from flask import Blueprint, g, jsonify
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError

from app.auth import (
    get_expense_or_404,
    get_group_or_404,
    get_member_or_404,
    login_required,
)
from app.models import Expense, ExpenseSplit, Group, Member, User, db
from app.services import (
    calculate_balances,
    compute_equal_splits,
    simplify_debts,
    validate_split_members,
)
from app.validation import (
    ValidationError,
    clean_email,
    clean_text,
    get_json_object,
    parse_amount_paise,
    parse_id,
    parse_id_list,
)

api = Blueprint('api', __name__)


# ---------- HEALTH (public) ----------

@api.route('/health', methods=['GET'])
def health():
    """Used by Render's health check. Also proves the database is reachable."""
    db.session.execute(text('SELECT 1'))
    return jsonify({'status': 'ok'})


# ---------- GROUPS ----------

@api.route('/groups', methods=['POST'])
@login_required
def create_group():
    """The creator becomes the owner AND the first member (linked to their account)."""
    data = get_json_object()
    user = g.current_user
    group = Group(name=clean_text(data.get('name'), 'name', 100), owner_id=user.id)
    group.members.append(Member(name=user.name, user_id=user.id))
    db.session.add(group)
    db.session.commit()
    return jsonify(group.to_dict(user.id)), 201


@api.route('/groups', methods=['GET'])
@login_required
def list_groups():
    """Only the groups the current user owns or is a member of."""
    user_id = g.current_user.id
    groups = (
        Group.query.filter(
            or_(
                Group.owner_id == user_id,
                Group.id.in_(select(Member.group_id).where(Member.user_id == user_id)),
            )
        )
        .order_by(Group.id)
        .all()
    )
    return jsonify([grp.to_dict(user_id) for grp in groups])


@api.route('/groups/<int:group_id>', methods=['GET'])
@login_required
def get_group(group_id):
    group = get_group_or_404(group_id)
    result = group.to_dict(g.current_user.id)
    result['members'] = [m.to_dict() for m in group.members]
    return jsonify(result)


@api.route('/groups/<int:group_id>', methods=['DELETE'])
@login_required
def delete_group(group_id):
    """Any participant can use a group, but only its owner can delete it."""
    group = get_group_or_404(group_id)
    if group.owner_id != g.current_user.id:
        return jsonify({'error': 'only the group owner can delete this group'}), 403
    db.session.delete(group)
    db.session.commit()
    return jsonify({'message': 'deleted'}), 200


# ---------- MEMBERS ----------

@api.route('/groups/<int:group_id>/members', methods=['POST'])
@login_required
def add_member(group_id):
    """
    { "name": "Sam" }                            -> a plain member (no account needed)
    { "name": "Sam", "email": "sam@x.com" }      -> also links Sam's registered account,
                                                    so Sam can open this group too.
    """
    group = get_group_or_404(group_id)
    data = get_json_object()
    name = clean_text(data.get('name'), 'name', 100)

    linked_user = None
    if data.get('email') is not None:
        email = clean_email(data['email'])
        linked_user = User.query.filter_by(email=email).first()
        if linked_user is None:
            raise ValidationError('no registered user with that email')
        if Member.query.filter_by(group_id=group.id, user_id=linked_user.id).first():
            return jsonify({'error': 'that user is already in this group'}), 409

    duplicate = Member.query.filter(
        Member.group_id == group_id,
        func.lower(Member.name) == name.lower(),
    ).first()
    if duplicate:
        return jsonify({'error': f'a member named "{name}" already exists in this group'}), 409

    member = Member(
        name=name,
        group_id=group_id,
        user_id=linked_user.id if linked_user else None,
    )
    db.session.add(member)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'that user is already in this group'}), 409
    return jsonify(member.to_dict()), 201


@api.route('/groups/<int:group_id>/members', methods=['GET'])
@login_required
def list_members(group_id):
    get_group_or_404(group_id)
    members = Member.query.filter_by(group_id=group_id).order_by(Member.id).all()
    return jsonify([m.to_dict() for m in members])


@api.route('/members/<int:member_id>', methods=['DELETE'])
@login_required
def delete_member(member_id):
    """Blocked when the member is part of any expense, to keep balances correct."""
    member = get_member_or_404(member_id)

    has_expenses = Expense.query.filter_by(paid_by_id=member_id).first()
    has_splits = ExpenseSplit.query.filter_by(member_id=member_id).first()
    if has_expenses or has_splits:
        return jsonify({'error': 'cannot delete member with existing expenses. Delete their expenses first.'}), 400

    db.session.delete(member)
    db.session.commit()
    return jsonify({'message': 'deleted'}), 200


# ---------- EXPENSES ----------

def _check_members_in_group(group_id, paid_by_id, split_ids):
    """Payer and everyone in the split must belong to this group."""
    if not Member.query.filter_by(id=paid_by_id, group_id=group_id).first():
        raise ValidationError('paid_by_id does not belong to this group')
    invalid_ids = validate_split_members(group_id, split_ids)
    if invalid_ids:
        raise ValidationError(f'these member_ids do not belong to this group: {invalid_ids}')


def _replace_splits(expense, amount_paise, split_ids):
    """Delete the expense's old splits and create fresh equal splits."""
    expense.splits.clear()
    db.session.flush()  # run the DELETEs before the INSERTs (unique constraint)
    shares = compute_equal_splits(amount_paise, split_ids)
    for member_id in split_ids:
        expense.splits.append(ExpenseSplit(member_id=member_id, share_paise=shares[member_id]))


@api.route('/groups/<int:group_id>/expenses', methods=['POST'])
@login_required
def add_expense(group_id):
    """
    {
      "description": "Dinner",
      "amount": 1200.50,           // rupees, max 2 decimals
      "paid_by_id": 1,
      "split_between": [1, 2, 3]   // equal split, no duplicate ids
    }
    """
    get_group_or_404(group_id)
    data = get_json_object()

    description = clean_text(data.get('description'), 'description', 200)
    amount_paise = parse_amount_paise(data.get('amount'))
    paid_by_id = parse_id(data.get('paid_by_id'), 'paid_by_id')
    split_ids = parse_id_list(data.get('split_between'), 'split_between')
    _check_members_in_group(group_id, paid_by_id, split_ids)

    expense = Expense(
        description=description,
        amount_paise=amount_paise,
        paid_by_id=paid_by_id,
        group_id=group_id,
    )
    db.session.add(expense)
    _replace_splits(expense, amount_paise, split_ids)
    db.session.commit()
    return jsonify(expense.to_dict()), 201


@api.route('/groups/<int:group_id>/expenses', methods=['GET'])
@login_required
def list_expenses(group_id):
    get_group_or_404(group_id)
    expenses = (
        Expense.query.filter_by(group_id=group_id)
        .order_by(Expense.created_at.desc(), Expense.id.desc())
        .all()
    )
    return jsonify([e.to_dict() for e in expenses])


@api.route('/groups/<int:group_id>/expenses/by-member/<int:member_id>', methods=['GET'])
@login_required
def expenses_by_member(group_id, member_id):
    """Expenses a member paid for or is part of."""
    get_group_or_404(group_id)
    Member.query.filter_by(id=member_id, group_id=group_id).first_or_404()
    expenses = (
        Expense.query.filter(
            Expense.group_id == group_id,
            or_(
                Expense.paid_by_id == member_id,
                Expense.splits.any(ExpenseSplit.member_id == member_id),
            ),
        )
        .order_by(Expense.created_at.desc(), Expense.id.desc())
        .all()
    )
    return jsonify([e.to_dict() for e in expenses])


@api.route('/expenses/<int:expense_id>', methods=['PUT'])
@login_required
def update_expense(expense_id):
    """
    Partial update: send only the fields to change. Everything is validated
    BEFORE anything is modified. If `amount` or `split_between` is sent, the
    equal split is recalculated from scratch.
    """
    expense = get_expense_or_404(expense_id)
    data = get_json_object()

    editable = ('description', 'amount', 'paid_by_id', 'split_between')
    if not any(field in data for field in editable):
        raise ValidationError(f'send at least one of: {", ".join(editable)}')

    description = clean_text(data['description'], 'description', 200) if 'description' in data else expense.description
    amount_paise = parse_amount_paise(data['amount']) if 'amount' in data else expense.amount_paise
    paid_by_id = parse_id(data['paid_by_id'], 'paid_by_id') if 'paid_by_id' in data else expense.paid_by_id
    split_ids = (
        parse_id_list(data['split_between'], 'split_between')
        if 'split_between' in data
        else [s.member_id for s in expense.splits]
    )
    _check_members_in_group(expense.group_id, paid_by_id, split_ids)

    expense.description = description
    expense.paid_by_id = paid_by_id
    expense.amount_paise = amount_paise
    if 'amount' in data or 'split_between' in data:
        _replace_splits(expense, amount_paise, split_ids)

    db.session.commit()
    return jsonify(expense.to_dict()), 200


@api.route('/expenses/<int:expense_id>', methods=['DELETE'])
@login_required
def delete_expense(expense_id):
    expense = get_expense_or_404(expense_id)
    db.session.delete(expense)
    db.session.commit()
    return jsonify({'message': 'deleted'}), 200


# ---------- BALANCES & SETTLEMENTS ----------

@api.route('/groups/<int:group_id>/balances', methods=['GET'])
@login_required
def get_balances(group_id):
    """Positive = is owed money. Negative = owes money."""
    get_group_or_404(group_id)
    return jsonify(calculate_balances(group_id))


@api.route('/groups/<int:group_id>/settlements', methods=['GET'])
@login_required
def get_settlements(group_id):
    """Simplified list of payments that settles every debt in the group."""
    get_group_or_404(group_id)
    balances = calculate_balances(group_id)
    settlements = simplify_debts(balances)
    return jsonify({
        'balances': balances,
        'settlements': settlements,
        'transaction_count': len(settlements),
    })
