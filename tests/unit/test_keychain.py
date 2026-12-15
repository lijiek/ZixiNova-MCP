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
