import pytest

from mortis_engine.security import check_new_secret, clean_text


@pytest.mark.parametrize("token", ["abc+def/ghi=", "+abc", "/abc==", "~abc._-123", "abc.def_ghi-123",
                                   "ghs_sample+more/parts="])
def test_clean_text_redacts_complete_bearer_token(token):
    assert clean_text(f'Authorization: bEaReR {token}, next="value"') == (
        'Authorization: bEaReR [redacted], next="value"'
    )


def test_clean_text_redacts_multiple_bearer_tokens_and_known_secrets():
    assert clean_text("Bearer abc+/=~\nBearer /def==\nkey=fixture-secret", ("fixture-secret",)) == (
        "Bearer [redacted]\nBearer [redacted]\nkey=[redacted]"
    )


def test_secret_with_surrounding_whitespace_is_redacted_without_it():
    assert clean_text("error: abcdefgh-123 failed", ("  abcdefgh-123\n",)) == "error: [redacted] failed"
    # A short trimmed form is ordinary text, so only the exact saved value is redacted.
    assert clean_text("flag=true, ' true '", ("  true  ",)) == "flag=true, ' true '"
    assert clean_text("x  true  y", ("  true  ",)) == "x[redacted]y"
    # Secrets can arrive as a one-shot generator.
    assert clean_text("x  true  y", (value for value in ["  true  "])) == "x[redacted]y"


def test_multi_line_secret_keeps_its_empty_line_unmarked():
    assert clean_text("pre first\n\nthird post", ("first\n\nthird",), preserve_lines=True) == (
        "pre [redacted]\n\n[redacted] post"
    )
    # Serialized findings hold the secret with escaped newlines.
    assert clean_text('pre "first\\n\\nthird" post', ("first\n\nthird",), preserve_lines=True) == (
        'pre "[redacted]\\n\\n[redacted]" post'
    )


@pytest.mark.parametrize("value,accepted", [
    ("", True), ("12345678", True), (" 12345678\t", True), ("1234567", False), ("  1234567 ", False),
])
def test_new_secret_needs_eight_characters_without_surrounding_spaces(value, accepted):
    if accepted:
        check_new_secret(value, "Extra header values")
        return
    with pytest.raises(ValueError, match="Extra header values must have at least 8 characters") as error:
        check_new_secret(value, "Extra header values")
    assert value.strip() not in str(error.value)
