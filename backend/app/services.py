"""Business logic. No Flask request/response code lives here.

Every amount in this module is an INTEGER number of paise.
"""
import heapq

from sqlalchemy import func, select

from app.models import Expense, ExpenseSplit, Member, db
from app.money import paise_to_rupees


def compute_equal_splits(total_paise, member_ids):
    """
    Split `total_paise` equally among `member_ids`, guaranteeing the shares add up
    to EXACTLY `total_paise`. Any leftover paise (e.g. 100.00 / 3) go one each to
    the first members in the list.

    Returns {member_id: share_in_paise}.
    """
    member_ids = list(member_ids)
    if not member_ids:
        raise ValueError('member_ids cannot be empty')
    if len(set(member_ids)) != len(member_ids):
        raise ValueError('member_ids contains duplicates')

    base_share, remainder = divmod(total_paise, len(member_ids))
    return {
        member_id: base_share + (1 if index < remainder else 0)
        for index, member_id in enumerate(member_ids)
    }


def calculate_balances(group_id):
    """
    Net balance (in paise) of every member of a group.

        balance = total they paid - total of the shares they owe

    Positive = owed money. Negative = owes money. The balances of a group always
    add up to exactly zero because everything is an integer.
    """
    members = Member.query.filter_by(group_id=group_id).order_by(Member.id).all()

    paid_rows = db.session.execute(
        select(Expense.paid_by_id, func.sum(Expense.amount_paise))
        .where(Expense.group_id == group_id)
        .group_by(Expense.paid_by_id)
    ).all()
    owed_rows = db.session.execute(
        select(ExpenseSplit.member_id, func.sum(ExpenseSplit.share_paise))
        .join(Expense, ExpenseSplit.expense_id == Expense.id)
        .where(Expense.group_id == group_id)
        .group_by(ExpenseSplit.member_id)
    ).all()

    paid = {member_id: int(total) for member_id, total in paid_rows}
    owed = {member_id: int(total) for member_id, total in owed_rows}

    result = []
    for member in members:
        balance_paise = paid.get(member.id, 0) - owed.get(member.id, 0)
        result.append({
            'member_id': member.id,
            'member_name': member.name,
            'balance_paise': balance_paise,
            'balance': paise_to_rupees(balance_paise),
        })
    return result


def validate_split_members(group_id, member_ids):
    """Return the ids in `member_ids` that do NOT belong to this group (empty = all valid)."""
    valid_ids = {m.id for m in Member.query.filter_by(group_id=group_id).all()}
    return [member_id for member_id in member_ids if member_id not in valid_ids]


def simplify_debts(balances):
    """
    Turn net balances into a small list of "who pays whom" transactions.

    `balances` is a list of dicts with `member_id`, `member_name`, `balance_paise`.

    Greedy max-heap matching: repeatedly pair the person owed the most with the
    person who owes the most and settle min(owed, owes). Runs in O(n log n) and
    never needs more than (people - 1) transactions. It is a heuristic: the true
    minimum is NP-hard, so it is not always optimal.

    Because balances are integers there is no "close enough to zero" fudge factor:
    a balance is either exactly 0 (settled) or it is not.
    """
    creditors = []  # max-heap via negation: (-amount, member_id, name)
    debtors = []    # same, stored as positive amounts owed

    for entry in balances:
        amount = entry['balance_paise']
        if amount > 0:
            heapq.heappush(creditors, (-amount, entry['member_id'], entry['member_name']))
        elif amount < 0:
            heapq.heappush(debtors, (amount, entry['member_id'], entry['member_name']))

    transactions = []
    while creditors and debtors:
        neg_credit, creditor_id, creditor_name = heapq.heappop(creditors)
        neg_debt, debtor_id, debtor_name = heapq.heappop(debtors)
        credit, debt = -neg_credit, -neg_debt

        settled = min(credit, debt)
        transactions.append({
            'from': debtor_name,
            'from_id': debtor_id,
            'to': creditor_name,
            'to_id': creditor_id,
            'amount': paise_to_rupees(settled),
            'amount_paise': settled,
        })

        if credit > settled:
            heapq.heappush(creditors, (-(credit - settled), creditor_id, creditor_name))
        if debt > settled:
            heapq.heappush(debtors, (-(debt - settled), debtor_id, debtor_name))

    return transactions
