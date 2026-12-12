import pytest

from app.validation import (
    ValidationError,
    clean_text,
    parse_amount_paise,
    parse_id,
    parse_id_list,
)


# ---------- parse_amount_paise ----------

@pytest.mark.parametrize('value, expected', [
    (1, 100),
    (1200, 120000),
    (19.99, 1999),
    (0.01, 1),
    ('12.50', 1250),
    (' 7 ', 700),
    (10000000, 1_000_000_000),  # exactly the maximum
])
def test_parse_amount_paise_valid(value, expected):
    assert parse_amount_paise(value) == expected


@pytest.mark.parametrize('value', [
    None, 'abc', '', '   ', True, False, [], {}, 0, -5, '-1', 0.0,
    float('nan'), float('inf'), '1.234', 10.005, 10000000.01, 1e22,
    0.1 + 0.2,  # 0.30000000000000004: a float artefact, not a real amount
])
def test_parse_amount_paise_invalid(value):
    with pytest.raises(ValidationError):
        parse_amount_paise(value)


# ---------- clean_text ----------

def test_clean_text_trims_whitespace():
    assert clean_text('  Dinner  ', 'description', 200) == 'Dinner'


@pytest.mark.parametrize('value', [None, '', '   ', '\t\n', 123, ['x']])
def test_clean_text_rejects_missing_blank_or_wrong_type(value):
    with pytest.raises(ValidationError):
        clean_text(value, 'name', 100)


def test_clean_text_rejects_too_long():
    with pytest.raises(ValidationError):
        clean_text('x' * 101, 'name', 100)
    assert clean_text('x' * 100, 'name', 100) == 'x' * 100


# ---------- parse_id / parse_id_list ----------

@pytest.mark.parametrize('value', [None, 0, -1, '1', 1.5, True, [], {}])
def test_parse_id_invalid(value):
    with pytest.raises(ValidationError):
        parse_id(value, 'paid_by_id')


def test_parse_id_valid():
    assert parse_id(7, 'paid_by_id') == 7


def test_parse_id_list_valid():
    assert parse_id_list([3, 1, 2], 'split_between') == [3, 1, 2]


def test_parse_id_list_rejects_duplicates():
    with pytest.raises(ValidationError, match='duplicate'):
        parse_id_list([1, 2, 2], 'split_between')


@pytest.mark.parametrize('value', [None, [], 'abc', {}, [1, 'x'], [1, None], [True], [0]])
def test_parse_id_list_invalid(value):
    with pytest.raises(ValidationError):
        parse_id_list(value, 'split_between')


def test_parse_id_list_rejects_huge_lists():
    with pytest.raises(ValidationError):
        parse_id_list(list(range(1, 102)), 'split_between')
