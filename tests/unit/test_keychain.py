"""Unit tests for the credential store (file backend; keychain probed safely)."""

import json
import stat

from zixinova_mcp.keychain import CredentialStore


def test_file_backend_roundtrip(tmp_path):
    store = CredentialStore(backend="file", creds_dir=str(tmp_path))
    assert store.backend == "file"
    store.set("access_token", "tok-123")
    assert store.get("access_token") == "tok-123"
    store.delete("access_token")
    assert store.get("access_token") is None


def test_file_backend_permissions(tmp_path):
    store = CredentialStore(backend="file", creds_dir=str(tmp_path))
    store.set("access_token", "tok-123")
    path = tmp_path / "credentials.json"
    assert path.exists()
    mode = stat.S_IMODE(path.stat().st_mode)
    assert mode == 0o600
    data = json.loads(path.read_text())
    assert data == {"access_token": "tok-123"}


def test_backend_warning_for_file(tmp_path):
    store = CredentialStore(backend="file", creds_dir=str(tmp_path))
    warning = store.backend_warning()
    assert warning is not None
    assert "0600" in warning


def test_keychain_failure_stderr_is_scrubbed(tmp_path, monkeypatch):
    """B-5: a failing `security` CLI must never leak secrets from stderr."""
    class FakeProc:
        returncode = 51
        stderr = 'security: SecKeychainSearch "password=SuperSecret9" failed'
        stdout = ""

    def fake_run(*args, **kwargs):
        return FakeProc()

    monkeypatch.setattr("zixinova_mcp.keychain.subprocess.run", fake_run)
    store = CredentialStore(backend="keychain", creds_dir=str(tmp_path))
    import pytest
    with pytest.raises(RuntimeError) as ei:
        store.set("access_token", "tok-123")
    assert "SuperSecret9" not in str(ei.value)
