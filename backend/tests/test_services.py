import random

import pytest

from app.models import Expense, ExpenseSplit, Group, Member, db
from app.services import calculate_balances, compute_equal_splits, simplify_debts


def entry(member_id, name, balance_paise):
    return {'member_id': member_id, 'member_name': name, 'balance_paise': balance_paise}


# ---------- compute_equal_splits (all values are integer paise) ----------

def test_equal_split_divides_evenly():
    assert compute_equal_splits(30000, [1, 2, 3]) == {1: 10000, 2: 10000, 3: 10000}


def test_equal_split_with_remainder_sums_exactly():
    """Rs 100.00 / 3 can't divide evenly - but the shares must still add up to 10000 paise."""
    shares = compute_equal_splits(10000, [1, 2, 3])
    assert sum(shares.values()) == 10000
    assert shares == {1: 3334, 2: 3333, 3: 3333}


def test_equal_split_single_member():
    assert compute_equal_splits(50000, [1]) == {1: 50000}


def test_equal_split_one_paisa_among_three():
    assert compute_equal_splits(1, [1, 2, 3]) == {1: 1, 2: 0, 3: 0}


def test_equal_split_large_group_no_drift():
    """Regression: the old float version could drift. Integers cannot."""
    shares = compute_equal_splits(100000, list(range(1, 8)))
    assert sum(shares.values()) == 100000
    assert max(shares.values()) - min(shares.values()) <= 1


@pytest.mark.parametrize('total', [1, 7, 99, 100, 1001, 123457, 999999999])
@pytest.mark.parametrize('people', [1, 2, 3, 7, 13])
def test_equal_split_always_sums_and_is_fair(total, people):
    shares = compute_equal_splits(total, list(range(people)))
    assert sum(shares.values()) == total
    assert max(shares.values()) - min(shares.values()) <= 1


def test_equal_split_rejects_empty_and_duplicates():
    with pytest.raises(ValueError):
        compute_equal_splits(100, [])
    with pytest.raises(ValueError):
        compute_equal_splits(100, [1, 2, 2])


# ---------- simplify_debts ----------

def test_simplify_debts_simple_case():
    balances = [entry(1, 'A', 90000), entry(2, 'B', -30000), entry(3, 'C', -60000)]
    settlements = simplify_debts(balances)
    assert len(settlements) == 2
    assert sum(s['amount_paise'] for s in settlements) == 90000
    assert all(s['to'] == 'A' for s in settlements)


def test_simplify_debts_already_settled():
    assert simplify_debts([entry(1, 'A', 0), entry(2, 'B', 0)]) == []


def test_simplify_debts_empty_group():
    assert simplify_debts([]) == []


def test_simplify_debts_single_debtor_multiple_creditors():
    balances = [entry(1, 'A', 10000), entry(2, 'B', 20000), entry(3, 'C', -30000)]
    settlements = simplify_debts(balances)
    assert {s['from'] for s in settlements} == {'C'}
    assert sum(s['amount_paise'] for s in settlements) == 30000


def test_simplify_debts_conserves_money_for_independent_pairs():
    balances = [
        entry(1, 'A', 20000), entry(2, 'B', -20000),
        entry(3, 'C', 60000), entry(4, 'D', -60000),
    ]
    settlements = simplify_debts(balances)
    assert sum(s['amount_paise'] for s in settlements) == 80000


def test_simplify_debts_amount_is_rupees_for_display():
    settlements = simplify_debts([entry(1, 'A', 12345), entry(2, 'B', -12345)])
    assert settlements[0]['amount'] == 123.45
    assert settlements[0]['amount_paise'] == 12345


def test_simplify_debts_never_exceeds_n_minus_1_transactions():
    balances = [entry(1, 'A', 15000), entry(2, 'B', -5000), entry(3, 'C', -10000)]
    assert len(simplify_debts(balances)) <= len(balances) - 1


def test_simplify_debts_random_groups_settle_everyone_exactly():
    """
    Property test: for many random groups, applying the suggested payments must
    bring EVERY member to exactly zero, using at most n-1 payments.
    """
    rng = random.Random(42)
    for _ in range(300):
        n = rng.randint(2, 9)
        amounts = [rng.randint(-100000, 100000) for _ in range(n - 1)]
        amounts.append(-sum(amounts))  # balances always sum to zero
        balances = [entry(i, f'P{i}', amt) for i, amt in enumerate(amounts)]

        settlements = simplify_debts(balances)

        net = {b['member_id']: b['balance_paise'] for b in balances}
        for s in settlements:
            net[s['from_id']] += s['amount_paise']  # debtor pays -> balance rises
            net[s['to_id']] -= s['amount_paise']    # creditor receives -> balance falls
        assert all(v == 0 for v in net.values())
        assert len(settlements) <= n - 1


# ---------- calculate_balances (needs the database) ----------

def test_calculate_balances_matches_expenses_exactly(app):
    group = Group(name='G')
    group.members = [Member(name='A'), Member(name='B'), Member(name='C')]
    db.session.add(group)
    db.session.flush()
    a, b, c = group.members

    # A paid Rs 100.00, split 3 ways -> shares 33.34 / 33.33 / 33.33
    expense = Expense(description='x', amount_paise=10000, paid_by_id=a.id, group_id=group.id)
    shares = compute_equal_splits(10000, [a.id, b.id, c.id])
    expense.splits = [ExpenseSplit(member_id=mid, share_paise=s) for mid, s in shares.items()]
    db.session.add(expense)
    db.session.commit()

    balances = {x['member_name']: x['balance_paise'] for x in calculate_balances(group.id)}
    assert balances == {'A': 6666, 'B': -3333, 'C': -3333}
    assert sum(balances.values()) == 0


def test_calculate_balances_empty_group(app):
    group = Group(name='Empty')
    db.session.add(group)
    db.session.commit()
    assert calculate_balances(group.id) == []
