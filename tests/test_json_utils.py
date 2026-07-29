from sweagent.utils.json_utils import extract_first_json

def test_extract_json_plain():
    assert extract_first_json('{"a": 1}') == {'a': 1}

def test_extract_json_fenced():
    assert extract_first_json('```json\n{"a": 2}\n```') == {'a': 2}

def test_extract_json_embedded():
    assert extract_first_json('hello {"a": 3} world') == {'a': 3}
