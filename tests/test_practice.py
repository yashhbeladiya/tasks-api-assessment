import pytest

def is_valid_name(name):
    len_name = len(name.strip())
    return len_name >=1 and len_name <= 100
    
@pytest.mark.parametrize("name, expected", [
    pytest.param("", False, id="empty-no-char-no-space"),
    pytest.param(" ", False, id="space-only"),
    pytest.param("a", True, id="1-char-min-limit"), 
    pytest.param("a" * 100, True, id="100-chars-max-limit"),
    pytest.param("a" * 101, False, id="101-chars-limit-exceed"),
    pytest.param(" a ", True, id="space-around-name"),
    pytest.param(" " + "a" * 100 + " ", True, id="100-chars-after-trim")
])

def test_name_length(name, expected):
    assert is_valid_name(name) == expected