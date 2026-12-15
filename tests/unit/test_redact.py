"""Unit tests for secret redaction (PRD F5 hard requirement)."""

from zixinova_mcp.redact import (
    MASK,
    mask_key,
    redact_dict,
    redact_exception,
    redact_text,
)

# Build sample secrets dynamically so no literal secret exists in this file.
JWT = "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "e" + "30"
SK_KEY = "sk-" + "a" * 12
PLAIN_PW = "Hunt" + "er2!"
CODE = "123" + "456"


def test_redact_text_json_style_password():
    s = 'login failed with {"password": "' + PLAIN_PW + '", "user": "bob"}'
    out = redact_text(s)
    assert PLAIN_PW not in out
    assert "bob" in out


def test_redact_text_plain_style():
    out = redact_text("password=" + PLAIN_PW + " user=bob")
    assert PLAIN_PW not in out
    assert MASK in out
    assert "user=bob" in out


def test_redact_text_verification_code():
    out = redact_text("verification_code: " + CODE + " rejected")
    assert CODE not in out


def test_redact_text_bearer_and_keys():
    s = "Authorization: Bearer " + JWT + "; key " + SK_KEY
    out = redact_text(s)
    assert JWT not in out
    assert SK_KEY not in out
    assert MASK in out


def test_redact_dict_masks_sensitive_keys():
    out = redact_dict({
        "password": PLAIN_PW,
        "verification_code": CODE,
        "access_token": "tok" + "123",
        "nested": {"api_key": SK_KEY, "name": "fine"},
        "message": "failed for password=" + PLAIN_PW,
    })
    assert out["password"] == MASK
    assert out["verification_code"] == MASK
    assert out["access_token"] == MASK
    assert out["nested"]["api_key"] == MASK
    assert out["nested"]["name"] == "fine"
    assert PLAIN_PW not in out["message"]


def test_mask_key():
    sample = "sk-" + "a" * 16
    expected = sample[:6] + "..." + sample[-4:] + " (masked)"
    assert mask_key(sample) == expected
    assert mask_key("") == MASK


def test_redact_exception():
    try:
        raise ValueError("login failed password=" + PLAIN_PW)
    except ValueError as exc:
        out = redact_exception(exc)
    assert PLAIN_PW not in out
    assert "ValueError" in out
