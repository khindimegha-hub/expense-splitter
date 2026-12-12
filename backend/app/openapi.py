"""OpenAPI 3 description of the API + a Swagger UI page.

    GET /api/openapi.json   the machine-readable spec
    GET /api/docs           interactive documentation (click "Authorize" and paste a token)

tests/test_openapi.py fails if a route is added or removed without updating this file.
"""
from flask import Blueprint, jsonify

docs = Blueprint('docs', __name__)


def _ref(name):
    return {'$ref': f'#/components/schemas/{name}'}


def _json(schema):
    return {'application/json': {'schema': schema}}


def _path_param(name):
    return {'name': name, 'in': 'path', 'required': True, 'schema': {'type': 'integer'}}


ERRORS = {
    400: 'Invalid input',
    401: 'Missing, invalid or expired token',
    403: 'Not allowed (e.g. only the group owner can delete a group)',
    404: 'Not found (also returned for groups the caller is not part of)',
    409: 'Conflict (duplicate)',
}


def _operation(summary, tag, *, params=(), body=None, ok=200, response=None, errors=(401,), public=False):
    responses = {str(ok): {'description': 'Success'}}
    if response is not None:
        responses[str(ok)]['content'] = _json(response)
    for code in errors:
        responses[str(code)] = {'description': ERRORS[code], 'content': _json(_ref('Error'))}
    operation = {
        'summary': summary,
        'tags': [tag],
        'parameters': [_path_param(p) for p in params],
        'responses': responses,
    }
    if body is not None:
        operation['requestBody'] = {'required': True, 'content': _json(body)}
    if public:
        operation['security'] = []
    return operation


def _array(schema):
    return {'type': 'array', 'items': schema}


G, M, E = 'group_id', 'member_id', 'expense_id'

SPEC = {
    'openapi': '3.0.3',
    'info': {
        'title': 'Expense Splitter API',
        'version': '2.0.0',
        'description': (
            'Split group expenses and compute the minimum set of payments that settles everyone. '
            'All money is stored as integer paise; `amount` fields in responses are rupee floats '
            'for display and `*_paise` fields are the exact integers.'
        ),
    },
    'servers': [{'url': '/'}],
    'security': [{'bearerAuth': []}],
    'tags': [{'name': 'Auth'}, {'name': 'Groups'}, {'name': 'Members'}, {'name': 'Expenses'}, {'name': 'Balances'}],
    'paths': {
        '/api/health': {
            'get': _operation('Health check (public)', 'Auth', response={'type': 'object'}, errors=(), public=True),
        },
        '/api/auth/register': {
            'post': _operation('Create an account', 'Auth', body=_ref('RegisterRequest'), ok=201,
                               response=_ref('AuthResponse'), errors=(400, 409), public=True),
        },
        '/api/auth/login': {
            'post': _operation('Log in and get a token', 'Auth', body=_ref('LoginRequest'),
                               response=_ref('AuthResponse'), errors=(400, 401), public=True),
        },
        '/api/auth/me': {
            'get': _operation('Current user', 'Auth', response=_ref('User')),
        },
        '/api/groups': {
            'get': _operation('List the groups you own or belong to', 'Groups', response=_array(_ref('Group'))),
            'post': _operation('Create a group (you become owner and first member)', 'Groups',
                               body=_ref('GroupCreate'), ok=201, response=_ref('Group'), errors=(400, 401)),
        },
        '/api/groups/{group_id}': {
            'get': _operation('Group details with members', 'Groups', params=(G,),
                              response=_ref('GroupDetail'), errors=(401, 404)),
            'delete': _operation('Delete a group (owner only)', 'Groups', params=(G,), errors=(401, 403, 404)),
        },
        '/api/groups/{group_id}/members': {
            'get': _operation('List members', 'Members', params=(G,), response=_array(_ref('Member')), errors=(401, 404)),
            'post': _operation('Add a member (optionally link a registered account by email)', 'Members',
                               params=(G,), body=_ref('MemberCreate'), ok=201, response=_ref('Member'),
                               errors=(400, 401, 404, 409)),
        },
        '/api/members/{member_id}': {
            'delete': _operation('Remove a member (blocked if they have expenses)', 'Members', params=(M,),
                                 errors=(400, 401, 404)),
        },
        '/api/groups/{group_id}/expenses': {
            'get': _operation('List expenses, newest first', 'Expenses', params=(G,),
                              response=_array(_ref('Expense')), errors=(401, 404)),
            'post': _operation('Add an expense, split equally', 'Expenses', params=(G,),
                               body=_ref('ExpenseCreate'), ok=201, response=_ref('Expense'), errors=(400, 401, 404)),
        },
        '/api/groups/{group_id}/expenses/by-member/{member_id}': {
            'get': _operation('Expenses a member paid for or is part of', 'Expenses', params=(G, M),
                              response=_array(_ref('Expense')), errors=(401, 404)),
        },
        '/api/expenses/{expense_id}': {
            'put': _operation('Edit an expense (send only the fields to change)', 'Expenses', params=(E,),
                              body=_ref('ExpenseUpdate'), response=_ref('Expense'), errors=(400, 401, 404)),
            'delete': _operation('Delete an expense', 'Expenses', params=(E,), errors=(401, 404)),
        },
        '/api/groups/{group_id}/balances': {
            'get': _operation('Net balance per member', 'Balances', params=(G,),
                              response=_array(_ref('Balance')), errors=(401, 404)),
        },
        '/api/groups/{group_id}/settlements': {
            'get': _operation('Simplified payments that settle all debts', 'Balances', params=(G,),
                              response=_ref('SettlementsResponse'), errors=(401, 404)),
        },
    },
    'components': {
        'securitySchemes': {'bearerAuth': {'type': 'http', 'scheme': 'bearer', 'bearerFormat': 'JWT'}},
        'schemas': {
            'Error': {'type': 'object', 'properties': {'error': {'type': 'string'}}},
            'RegisterRequest': {
                'type': 'object', 'required': ['email', 'password', 'name'],
                'properties': {
                    'email': {'type': 'string', 'format': 'email'},
                    'password': {'type': 'string', 'minLength': 8, 'maxLength': 128},
                    'name': {'type': 'string', 'maxLength': 100},
                },
            },
            'LoginRequest': {
                'type': 'object', 'required': ['email', 'password'],
                'properties': {'email': {'type': 'string'}, 'password': {'type': 'string'}},
            },
            'User': {
                'type': 'object',
                'properties': {'id': {'type': 'integer'}, 'email': {'type': 'string'}, 'name': {'type': 'string'}},
            },
            'AuthResponse': {
                'type': 'object',
                'properties': {'user': _ref('User'), 'token': {'type': 'string', 'description': 'JWT, sent as "Authorization: Bearer <token>"'}},
            },
            'GroupCreate': {
                'type': 'object', 'required': ['name'],
                'properties': {'name': {'type': 'string', 'maxLength': 100}},
            },
            'Group': {
                'type': 'object',
                'properties': {
                    'id': {'type': 'integer'}, 'name': {'type': 'string'},
                    'owner_id': {'type': 'integer', 'nullable': True},
                    'is_owner': {'type': 'boolean'},
                    'created_at': {'type': 'string', 'format': 'date-time'},
                    'member_count': {'type': 'integer'},
                },
            },
            'GroupDetail': {
                'allOf': [_ref('Group'), {'type': 'object', 'properties': {'members': _array(_ref('Member'))}}],
            },
            'MemberCreate': {
                'type': 'object', 'required': ['name'],
                'properties': {
                    'name': {'type': 'string', 'maxLength': 100},
                    'email': {'type': 'string', 'description': 'Optional. Email of a registered user to link to this member.'},
                },
            },
            'Member': {
                'type': 'object',
                'properties': {
                    'id': {'type': 'integer'}, 'name': {'type': 'string'}, 'group_id': {'type': 'integer'},
                    'user_id': {'type': 'integer', 'nullable': True},
                },
            },
            'ExpenseCreate': {
                'type': 'object', 'required': ['description', 'amount', 'paid_by_id', 'split_between'],
                'properties': {
                    'description': {'type': 'string', 'maxLength': 200},
                    'amount': {'type': 'number', 'description': 'Rupees, at most 2 decimals, > 0 and <= 10000000', 'example': 1200.5},
                    'paid_by_id': {'type': 'integer'},
                    'split_between': {'type': 'array', 'items': {'type': 'integer'}, 'minItems': 1, 'uniqueItems': True},
                },
            },
            'ExpenseUpdate': {
                'type': 'object',
                'description': 'Any subset of the ExpenseCreate fields.',
                'properties': {
                    'description': {'type': 'string'}, 'amount': {'type': 'number'},
                    'paid_by_id': {'type': 'integer'},
                    'split_between': {'type': 'array', 'items': {'type': 'integer'}, 'uniqueItems': True},
                },
            },
            'ExpenseSplit': {
                'type': 'object',
                'properties': {
                    'member_id': {'type': 'integer'}, 'member_name': {'type': 'string'},
                    'share_amount': {'type': 'number'}, 'share_paise': {'type': 'integer'},
                },
            },
            'Expense': {
                'type': 'object',
                'properties': {
                    'id': {'type': 'integer'}, 'description': {'type': 'string'},
                    'amount': {'type': 'number'}, 'amount_paise': {'type': 'integer'},
                    'paid_by': {'type': 'string'}, 'paid_by_id': {'type': 'integer'},
                    'group_id': {'type': 'integer'}, 'created_at': {'type': 'string', 'format': 'date-time'},
                    'splits': _array(_ref('ExpenseSplit')),
                },
            },
            'Balance': {
                'type': 'object',
                'properties': {
                    'member_id': {'type': 'integer'}, 'member_name': {'type': 'string'},
                    'balance': {'type': 'number', 'description': 'Rupees. Positive = is owed, negative = owes.'},
                    'balance_paise': {'type': 'integer'},
                },
            },
            'Settlement': {
                'type': 'object',
                'properties': {
                    'from': {'type': 'string'}, 'from_id': {'type': 'integer'},
                    'to': {'type': 'string'}, 'to_id': {'type': 'integer'},
                    'amount': {'type': 'number'}, 'amount_paise': {'type': 'integer'},
                },
            },
            'SettlementsResponse': {
                'type': 'object',
                'properties': {
                    'balances': _array(_ref('Balance')),
                    'settlements': _array(_ref('Settlement')),
                    'transaction_count': {'type': 'integer'},
                },
            },
        },
    },
}

SWAGGER_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Expense Splitter API docs</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14/swagger-ui.css">
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14/swagger-ui-bundle.js"></script>
  <script>
    window.ui = SwaggerUIBundle({ url: 'openapi.json', dom_id: '#swagger-ui' });
  </script>
</body>
</html>
"""


@docs.route('/openapi.json')
def openapi_spec():
    return jsonify(SPEC)


@docs.route('/docs')
def swagger_ui():
    return SWAGGER_PAGE, 200, {'Content-Type': 'text/html; charset=utf-8'}
