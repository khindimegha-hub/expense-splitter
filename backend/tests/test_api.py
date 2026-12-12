import pytest

from app.models import Expense, ExpenseSplit, db


# ---------- helpers ----------

def make_group(client, name='Flat 4B', members=('Meera', 'Sam', 'Ken')):
    group_id = client.post('/api/groups', json={'name': name}).get_json()['id']
    member_ids = [
        client.post(f'/api/groups/{group_id}/members', json={'name': m}).get_json()['id']
        for m in members
    ]
    return group_id, member_ids


def add_expense(client, group_id, **overrides):
    payload = {'description': 'Groceries', 'amount': 900}
    payload.update(overrides)
    return client.post(f'/api/groups/{group_id}/expenses', json=payload)


def balance_of(client, group_id, member_name):
    balances = client.get(f'/api/groups/{group_id}/balances').get_json()
    return next(b for b in balances if b['member_name'] == member_name)


# ---------- groups ----------

def test_create_group(client):
    response = client.post('/api/groups', json={'name': 'Trip to Manali'})
    assert response.status_code == 201
    data = response.get_json()
    assert data['name'] == 'Trip to Manali'
    assert 'id' in data


def test_create_group_without_name_fails(client):
    response = client.post('/api/groups', json={})
    assert response.status_code == 400


@pytest.mark.parametrize('name', ['', '   ', None, 123, 'x' * 101])
def test_create_group_rejects_bad_names(client, name):
    response = client.post('/api/groups', json={'name': name})
    assert response.status_code == 400
    assert 'error' in response.get_json()


def test_create_group_trims_name(client):
    response = client.post('/api/groups', json={'name': '  Goa  '})
    assert response.get_json()['name'] == 'Goa'


def test_non_json_body_is_a_400_not_a_500(client):
    response = client.post('/api/groups', data='not json', content_type='text/plain')
    assert response.status_code == 400
    assert response.get_json() == {'error': 'request body must be a JSON object'}


def test_json_array_body_is_a_400(client):
    assert client.post('/api/groups', json=[1, 2]).status_code == 400


def test_unknown_route_returns_json_404(client):
    response = client.get('/api/nope')
    assert response.status_code == 404
    assert response.get_json() == {'error': 'not found'}


def test_missing_group_returns_404(client):
    assert client.get('/api/groups/999').status_code == 404


def test_delete_group_removes_everything(client, app):
    group_id, ids = make_group(client)
    add_expense(client, group_id, paid_by_id=ids[0], split_between=ids)
    assert client.delete(f'/api/groups/{group_id}').status_code == 200
    assert client.get(f'/api/groups/{group_id}').status_code == 404
    assert Expense.query.count() == 0
    assert ExpenseSplit.query.count() == 0


def test_health_endpoint(client):
    assert client.get('/api/health').get_json() == {'status': 'ok'}


# ---------- members ----------

@pytest.mark.parametrize('name', ['', '   ', None, 5])
def test_add_member_rejects_bad_names(client, name):
    group_id, _ = make_group(client, members=())
    response = client.post(f'/api/groups/{group_id}/members', json={'name': name})
    assert response.status_code == 400


def test_add_member_rejects_duplicate_name_case_insensitive(client):
    group_id, _ = make_group(client, members=('Sam',))
    response = client.post(f'/api/groups/{group_id}/members', json={'name': ' sAM '})
    assert response.status_code == 409


def test_same_name_allowed_in_different_groups(client):
    make_group(client, 'One', members=('Sam',))
    group_two, _ = make_group(client, 'Two', members=())
    assert client.post(f'/api/groups/{group_two}/members', json={'name': 'Sam'}).status_code == 201


# ---------- expenses: the original integration flow ----------

def test_full_expense_flow(client):
    """
    Integration test: create a group, add members, add an expense,
    then verify balances and settlements are computed correctly.
    """
    group_id, member_ids = make_group(client)

    expense_res = add_expense(client, group_id, paid_by_id=member_ids[0], split_between=member_ids)
    assert expense_res.status_code == 201
    body = expense_res.get_json()
    splits = body['splits']
    assert len(splits) == 3
    assert sum(s['share_paise'] for s in splits) == 90000
    assert body['amount'] == 900.0
    assert body['amount_paise'] == 90000

    assert balance_of(client, group_id, 'Meera')['balance'] == 600.0

    settlements_data = client.get(f'/api/groups/{group_id}/settlements').get_json()
    assert settlements_data['transaction_count'] == 2


def test_expense_with_invalid_member_fails(client):
    """A member from a different group should never be allowed into a split."""
    group1, (alice,) = make_group(client, 'Group 1', members=('Asha',))
    _, (bob,) = make_group(client, 'Group 2', members=('Ben',))

    response = add_expense(client, group1, amount=100, paid_by_id=alice, split_between=[alice, bob])
    assert response.status_code == 400


def test_payer_from_another_group_fails(client):
    group1, (alice,) = make_group(client, 'Group 1', members=('Asha',))
    _, (bob,) = make_group(client, 'Group 2', members=('Ben',))
    response = add_expense(client, group1, paid_by_id=bob, split_between=[alice])
    assert response.status_code == 400


def test_delete_expense_updates_balances(client):
    group_id, (x, y) = make_group(client, members=('X', 'Y'))
    expense_id = add_expense(client, group_id, amount=200, paid_by_id=x, split_between=[x, y]).get_json()['id']

    assert balance_of(client, group_id, 'X')['balance'] == 100.0
    assert client.delete(f'/api/expenses/{expense_id}').status_code == 200
    assert balance_of(client, group_id, 'X')['balance'] == 0.0


def test_member_cannot_be_deleted_if_has_expenses(client):
    group_id, (p, q) = make_group(client, members=('P', 'Q'))
    add_expense(client, group_id, amount=100, paid_by_id=p, split_between=[p, q])
    assert client.delete(f'/api/members/{p}').status_code == 400


def test_member_without_expenses_can_be_deleted(client):
    group_id, (p,) = make_group(client, members=('P',))
    assert client.delete(f'/api/members/{p}').status_code == 200


# ---------- expenses: money correctness ----------

def test_one_third_split_adds_up_exactly(client):
    group_id, ids = make_group(client)
    body = add_expense(client, group_id, amount=100, paid_by_id=ids[0], split_between=ids).get_json()
    assert sorted(s['share_paise'] for s in body['splits']) == [3333, 3333, 3334]
    assert sum(s['share_paise'] for s in body['splits']) == 10000


def test_balances_always_sum_to_zero_after_many_awkward_expenses(client):
    """Regression for the old float bug: many 1/3 splits must never leave a residue."""
    group_id, ids = make_group(client)
    for amount in (100, 0.01, 19.99, 333.33, 1, 7.77, 1000.01):
        add_expense(client, group_id, amount=amount, paid_by_id=ids[1], split_between=ids)
    balances = client.get(f'/api/groups/{group_id}/balances').get_json()
    assert sum(b['balance_paise'] for b in balances) == 0


def test_amount_accepts_numeric_string(client):
    group_id, ids = make_group(client)
    response = add_expense(client, group_id, amount='19.99', paid_by_id=ids[0], split_between=ids)
    assert response.status_code == 201
    assert response.get_json()['amount_paise'] == 1999


# ---------- expenses: validation ----------

@pytest.mark.parametrize('amount', ['abc', None, True, [], {}, 0, -5, 'NaN', '1.234', 10.005, 1e22])
def test_expense_rejects_bad_amounts_with_400(client, amount):
    group_id, ids = make_group(client)
    response = add_expense(client, group_id, amount=amount, paid_by_id=ids[0], split_between=ids)
    assert response.status_code == 400
    assert 'error' in response.get_json()


@pytest.mark.parametrize('description', ['', '   ', None, 42, 'x' * 201])
def test_expense_rejects_bad_descriptions(client, description):
    group_id, ids = make_group(client)
    response = add_expense(client, group_id, description=description, paid_by_id=ids[0], split_between=ids)
    assert response.status_code == 400


def test_expense_rejects_duplicate_split_ids(client):
    group_id, ids = make_group(client)
    response = add_expense(client, group_id, paid_by_id=ids[0], split_between=[ids[1], ids[1], ids[2]])
    assert response.status_code == 400
    assert 'duplicate' in response.get_json()['error']
    assert Expense.query.count() == 0


@pytest.mark.parametrize('split', [[], None, 'abc', [1, 'x'], [True]])
def test_expense_rejects_bad_split_lists(client, split):
    group_id, ids = make_group(client)
    response = add_expense(client, group_id, paid_by_id=ids[0], split_between=split)
    assert response.status_code == 400


@pytest.mark.parametrize('missing', ['description', 'amount', 'paid_by_id', 'split_between'])
def test_expense_requires_every_field(client, missing):
    group_id, ids = make_group(client)
    payload = {'description': 'x', 'amount': 10, 'paid_by_id': ids[0], 'split_between': ids}
    del payload[missing]
    response = client.post(f'/api/groups/{group_id}/expenses', json=payload)
    assert response.status_code == 400


def test_expense_trims_description(client):
    group_id, ids = make_group(client)
    body = add_expense(client, group_id, description='  Dinner  ', paid_by_id=ids[0], split_between=ids).get_json()
    assert body['description'] == 'Dinner'


# ---------- expenses: update ----------

def test_update_amount_recomputes_splits(client):
    group_id, ids = make_group(client)
    expense_id = add_expense(client, group_id, amount=300, paid_by_id=ids[0], split_between=ids).get_json()['id']

    response = client.put(f'/api/expenses/{expense_id}', json={'amount': 100})
    assert response.status_code == 200
    body = response.get_json()
    assert body['amount_paise'] == 10000
    assert sum(s['share_paise'] for s in body['splits']) == 10000
    assert len(body['splits']) == 3


def test_update_split_between_changes_participants(client):
    group_id, ids = make_group(client)
    expense_id = add_expense(client, group_id, amount=100, paid_by_id=ids[0], split_between=ids).get_json()['id']

    body = client.put(f'/api/expenses/{expense_id}', json={'split_between': [ids[0], ids[1]]}).get_json()
    assert sorted(s['member_id'] for s in body['splits']) == sorted([ids[0], ids[1]])
    assert sorted(s['share_paise'] for s in body['splits']) == [5000, 5000]
    assert ExpenseSplit.query.filter_by(expense_id=expense_id).count() == 2


def test_update_description_only_keeps_splits(client):
    group_id, ids = make_group(client)
    expense_id = add_expense(client, group_id, paid_by_id=ids[0], split_between=ids).get_json()['id']
    body = client.put(f'/api/expenses/{expense_id}', json={'description': 'Veg'}).get_json()
    assert body['description'] == 'Veg'
    assert len(body['splits']) == 3


def test_update_with_invalid_data_changes_nothing(client):
    group_id, ids = make_group(client)
    expense_id = add_expense(client, group_id, amount=300, paid_by_id=ids[0], split_between=ids).get_json()['id']

    response = client.put(f'/api/expenses/{expense_id}', json={'description': 'Changed', 'amount': 'abc'})
    assert response.status_code == 400

    stored = client.get(f'/api/groups/{group_id}/expenses').get_json()[0]
    assert stored['description'] == 'Groceries'
    assert stored['amount_paise'] == 30000


def test_update_rejects_duplicate_ids_and_foreign_members(client):
    group_id, ids = make_group(client)
    _, (outsider,) = make_group(client, 'Other', members=('Zed',))
    expense_id = add_expense(client, group_id, paid_by_id=ids[0], split_between=ids).get_json()['id']

    assert client.put(f'/api/expenses/{expense_id}', json={'split_between': [ids[0], ids[0]]}).status_code == 400
    assert client.put(f'/api/expenses/{expense_id}', json={'split_between': [outsider]}).status_code == 400
    assert client.put(f'/api/expenses/{expense_id}', json={'paid_by_id': outsider}).status_code == 400


def test_update_requires_at_least_one_field(client):
    group_id, ids = make_group(client)
    expense_id = add_expense(client, group_id, paid_by_id=ids[0], split_between=ids).get_json()['id']
    assert client.put(f'/api/expenses/{expense_id}', json={}).status_code == 400


def test_update_changes_payer(client):
    group_id, ids = make_group(client)
    expense_id = add_expense(client, group_id, amount=300, paid_by_id=ids[0], split_between=ids).get_json()['id']
    client.put(f'/api/expenses/{expense_id}', json={'paid_by_id': ids[1]})
    assert balance_of(client, group_id, 'Sam')['balance'] == 200.0
    assert balance_of(client, group_id, 'Meera')['balance'] == -100.0


# ---------- expenses: listing ----------

def test_expenses_by_member(client):
    group_id, (a, b, c) = make_group(client)
    add_expense(client, group_id, description='AB', paid_by_id=a, split_between=[a, b])
    add_expense(client, group_id, description='C pays', paid_by_id=c, split_between=[c])

    names = [e['description'] for e in client.get(f'/api/groups/{group_id}/expenses/by-member/{b}').get_json()]
    assert names == ['AB']
    names = [e['description'] for e in client.get(f'/api/groups/{group_id}/expenses/by-member/{c}').get_json()]
    assert names == ['C pays']


def test_expenses_by_member_unknown_member_is_404(client):
    group_id, _ = make_group(client)
    assert client.get(f'/api/groups/{group_id}/expenses/by-member/9999').status_code == 404


def test_list_expenses_newest_first(client):
    group_id, ids = make_group(client)
    add_expense(client, group_id, description='first', paid_by_id=ids[0], split_between=ids)
    add_expense(client, group_id, description='second', paid_by_id=ids[0], split_between=ids)
    names = [e['description'] for e in client.get(f'/api/groups/{group_id}/expenses').get_json()]
    assert names == ['second', 'first']


# ---------- database-level guards ----------

def test_database_itself_rejects_duplicate_split_rows(client):
    """Even code that bypasses the API cannot create two split rows for one member."""
    from sqlalchemy.exc import IntegrityError

    group_id, ids = make_group(client)
    expense_id = add_expense(client, group_id, paid_by_id=ids[0], split_between=ids).get_json()['id']
    db.session.add(ExpenseSplit(expense_id=expense_id, member_id=ids[0], share_paise=1))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
