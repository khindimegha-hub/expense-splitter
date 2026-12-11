import re


def _flask_api_routes(app):
    """{(METHOD, '/api/groups/{group_id}')} for every real API route."""
    routes = set()
    for rule in app.url_map.iter_rules():
        if not rule.rule.startswith('/api/') or rule.rule in ('/api/docs', '/api/openapi.json'):
            continue
        path = re.sub(r'<(?:\w+:)?(\w+)>', r'{\1}', rule.rule)
        for method in rule.methods - {'HEAD', 'OPTIONS'}:
            routes.add((method, path))
    return routes


def test_spec_is_served_as_json(anon_client):
    response = anon_client.get('/api/openapi.json')
    assert response.status_code == 200
    spec = response.get_json()
    assert spec['openapi'].startswith('3.')
    assert 'bearerAuth' in spec['components']['securitySchemes']


def test_docs_page_is_served(anon_client):
    response = anon_client.get('/api/docs')
    assert response.status_code == 200
    assert b'swagger-ui' in response.data


def test_spec_matches_the_real_routes_exactly(anon_client, app):
    """Adding or removing an endpoint without updating app/openapi.py fails this test."""
    spec = anon_client.get('/api/openapi.json').get_json()
    documented = {
        (method.upper(), path)
        for path, operations in spec['paths'].items()
        for method in operations
    }
    assert documented == _flask_api_routes(app)


def test_every_schema_reference_resolves(anon_client):
    spec = anon_client.get('/api/openapi.json').get_json()
    schemas = spec['components']['schemas']
    references = set(re.findall(r'"#/components/schemas/(\w+)"', anon_client.get('/api/openapi.json').get_data(as_text=True)))
    assert references <= set(schemas)
