"""Group-level authorization: users may only see and change groups they belong to."""
from app.models import Expense, Group, Member, db


def alice_group_with_expense(client):
    """Alice (logged in via `client`) creates a group, one extra member and one expense."""
    group_id = client.post('/api/groups', json={'name': 'Alice Trip'}).get_json()['id']
    members = client.get(f'/api/groups/{group_id}/members').get_json()
    alice_member = members[0]['id']
    zed = client.post(f'/api/groups/{group_id}/members', json={'name': 'Zed'}).get_json()['id']
    expense_id = client.post(f'/api/groups/{group_id}/expenses', json={
        'description': 'Hotel', 'amount': 1000, 'paid_by_id': alice_member, 'split_between': [alice_member, zed],
    }).get_json()['id']
    return group_id, alice_member, zed, expense_id


# ---------- ownership & visibility ----------

def test_creator_is_owner_and_first_member(client):
    body = client.post('/api/groups', json={'name': 'Mine'}).get_json()
    assert body['is_owner'] is True
    assert body['member_count'] == 1
    group = client.get(f"/api/groups/{body['id']}").get_json()
    assert group['members'][0]['name'] == 'Alice'
    assert group['members'][0]['user_id'] is not None


def test_users_only_see_their_own_groups(client, other_client):
    client.post('/api/groups', json={'name': 'Alice only'})
    other_client.post('/api/groups', json={'name': 'Bob only'})

    assert [g['name'] for g in client.get('/api/groups').get_json()] == ['Alice only']
    assert [g['name'] for g in other_client.get('/api/groups').get_json()] == ['Bob only']


def test_stranger_gets_404_for_every_group_endpoint(client, other_client):
    group_id, _, zed, expense_id = alice_group_with_expense(client)

    forbidden = [
        other_client.get(f'/api/groups/{group_id}'),
        other_client.delete(f'/api/groups/{group_id}'),
        other_client.get(f'/api/groups/{group_id}/members'),
        other_client.post(f'/api/groups/{group_id}/members', json={'name': 'Mallory'}),
        other_client.get(f'/api/groups/{group_id}/expenses'),
        other_client.post(f'/api/groups/{group_id}/expenses', json={
            'description': 'x', 'amount': 1, 'paid_by_id': zed, 'split_between': [zed]}),
        other_client.get(f'/api/groups/{group_id}/expenses/by-member/{zed}'),
        other_client.get(f'/api/groups/{group_id}/balances'),
        other_client.get(f'/api/groups/{group_id}/settlements'),
        other_client.delete(f'/api/members/{zed}'),
        other_client.put(f'/api/expenses/{expense_id}', json={'description': 'hacked'}),
        other_client.delete(f'/api/expenses/{expense_id}'),
    ]
    assert [r.status_code for r in forbidden] == [404] * len(forbidden)


def test_stranger_attacks_change_nothing(client, other_client):
    group_id, _, zed, expense_id = alice_group_with_expense(client)

    other_client.delete(f'/api/groups/{group_id}')
    other_client.delete(f'/api/members/{zed}')
    other_client.put(f'/api/expenses/{expense_id}', json={'description': 'hacked', 'amount': 1})
    other_client.delete(f'/api/expenses/{expense_id}')

    assert db.session.get(Group, group_id) is not None
    assert db.session.get(Member, zed) is not None
    expense = db.session.get(Expense, expense_id)
    assert expense.description == 'Hotel'
    assert expense.amount_paise == 100000


def test_404_is_identical_for_missing_and_forbidden_groups(client, other_client):
    """A stranger cannot tell "exists but not yours" from "does not exist"."""
    group_id, *_ = alice_group_with_expense(client)
    forbidden = other_client.get(f'/api/groups/{group_id}')
    missing = other_client.get('/api/groups/99999')
    assert forbidden.status_code == missing.status_code == 404
    assert forbidden.get_json() == missing.get_json()


# ---------- sharing a group by linking an account ----------

def test_linking_an_account_gives_access(client, other_client):
    group_id, *_ = alice_group_with_expense(client)

    response = client.post(f'/api/groups/{group_id}/members', json={'name': 'Bob', 'email': 'bob@example.com'})
    assert response.status_code == 201
    assert response.get_json()['user_id'] is not None

    assert other_client.get(f'/api/groups/{group_id}').status_code == 200
    assert [g['name'] for g in other_client.get('/api/groups').get_json()] == ['Alice Trip']


def test_linked_user_can_work_in_group_but_cannot_delete_it(client, other_client):
    group_id, *_ = alice_group_with_expense(client)
    bob_member = client.post(
        f'/api/groups/{group_id}/members', json={'name': 'Bob', 'email': 'bob@example.com'}
    ).get_json()['id']

    # Bob can add an expense...
    response = other_client.post(f'/api/groups/{group_id}/expenses', json={
        'description': 'Cab', 'amount': 300, 'paid_by_id': bob_member, 'split_between': [bob_member],
    })
    assert response.status_code == 201

    # ...but only Alice (the owner) can delete the group.
    assert other_client.delete(f'/api/groups/{group_id}').status_code == 403
    assert client.get(f'/api/groups/{group_id}').get_json()['is_owner'] is True
    assert other_client.get(f'/api/groups/{group_id}').get_json()['is_owner'] is False
    assert client.delete(f'/api/groups/{group_id}').status_code == 200


def test_link_unknown_email_is_400(client):
    group_id, *_ = alice_group_with_expense(client)
    response = client.post(f'/api/groups/{group_id}/members', json={'name': 'Ghost', 'email': 'ghost@example.com'})
    assert response.status_code == 400


def test_link_invalid_email_is_400(client):
    group_id, *_ = alice_group_with_expense(client)
    response = client.post(f'/api/groups/{group_id}/members', json={'name': 'X', 'email': 'not-an-email'})
    assert response.status_code == 400


def test_same_account_cannot_be_linked_twice(client, other_client):
    group_id, *_ = alice_group_with_expense(client)
    first = client.post(f'/api/groups/{group_id}/members', json={'name': 'Bob', 'email': 'bob@example.com'})
    second = client.post(f'/api/groups/{group_id}/members', json={'name': 'Bobby', 'email': 'bob@example.com'})
    assert first.status_code == 201
    assert second.status_code == 409


def test_member_without_account_does_not_get_access(client, other_client):
    """Adding a plain member named 'Bob' (no email) must not let the user Bob in."""
    group_id, *_ = alice_group_with_expense(client)
    client.post(f'/api/groups/{group_id}/members', json={'name': 'Bob'})
    assert other_client.get(f'/api/groups/{group_id}').status_code == 404


def test_legacy_group_without_owner_is_inaccessible(client, app):
    """Groups that predate auth (owner_id NULL) are not visible to anyone."""
    legacy = Group(name='Legacy')
    db.session.add(legacy)
    db.session.commit()
    assert client.get(f'/api/groups/{legacy.id}').status_code == 404
    assert client.get('/api/groups').get_json() == []
