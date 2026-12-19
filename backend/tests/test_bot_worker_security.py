from app.bot_worker import parse_telegram_ids


def test_telegram_id_parser_keeps_valid_unique_ids():
    assert parse_telegram_ids("123456789, 987654321,123456789") == frozenset({"123456789", "987654321"})


def test_telegram_id_parser_rejects_invalid_and_empty_values():
    assert parse_telegram_ids("") == frozenset()
    assert parse_telegram_ids("abc,1234,12345678901234567") == frozenset()
