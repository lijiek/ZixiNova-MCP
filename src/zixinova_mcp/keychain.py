"""Local credential storage (PRD F5).

Preferred backend: macOS Keychain via the `security` CLI (no plaintext on
disk). Fallback: a 0600 JSON file (documented risk: plaintext at rest).

Accounts used:
  - "access_token"        -> upstream login access_token
  - "username"            -> last login username (non-secret, for UX)
  - "apikey:<name>:<id>"  -> full API key for local delivery
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from . import config
from .redact import redact_text


class CredentialStore:
    def __init__(self, backend: str | None = None, creds_dir: str | None = None):
        self.backend_name = (backend or os.environ.get(config.ENV_CRED_BACKEND, "auto")).lower()
        self._creds_dir = Path(creds_dir or os.environ.get(config.ENV_CREDS_DIR, config.DEFAULT_CREDS_DIR))
        self._backend: str | None = None  # resolved lazily: "keychain" | "file"

    # -- backend resolution ---------------------------------------------------
    def _resolve(self) -> str:
        if self._backend:
            return self._backend
        want = self.backend_name
        if want == "file":
            self._backend = "file"
        elif want == "keychain":
            self._backend = "keychain"
        else:  # auto
            self._backend = "keychain" if self._keychain_ok() else "file"
        return self._backend

    def _keychain_ok(self) -> bool:
        if shutil.which("security") is None:
            return False
        probe = "zixinova-mcp-probe"
        try:
            self._sec("add-generic-password", "-a", probe, "-s", config.KEYCHAIN_SERVICE,
                      "-w", "probe", "-U")
            got = self._sec("find-generic-password", "-a", probe, "-s",
                            config.KEYCHAIN_SERVICE, "-w")
            self._sec("delete-generic-password", "-a", probe, "-s", config.KEYCHAIN_SERVICE)
            return got.strip() == "probe"
        except Exception:
            return False

    @staticmethod
    def _sec(*args: str) -> str:
        proc = subprocess.run(
            ["security", *args], capture_output=True, text=True, timeout=10
        )
        if proc.returncode != 0:
            # B-5: scrub stderr before it can surface in any exception text;
            # command args (which may contain secrets) are never included.
            raise RuntimeError(redact_text(
                f"security CLI failed ({proc.returncode}): {proc.stderr.strip()}"
            ))
        return proc.stdout

    @property
    def backend(self) -> str:
        return self._resolve()

    def backend_warning(self) -> str | None:
        if self.backend == "file":
            return (
                "macOS Keychain unavailable; credentials fall back to a 0600 plaintext "
                f"file at {self._creds_dir / 'credentials.json'}. This is a documented "
                "risk: file contents are plaintext at rest. Install/use Keychain when possible."
            )
        return None

    # -- file backend ----------------------------------------------------------
    def _file_path(self) -> Path:
        return self._creds_dir / "credentials.json"

    def _file_read(self) -> dict:
        p = self._file_path()
        if not p.exists():
            return {}
        return json.loads(p.read_text(encoding="utf-8"))

    def _file_write(self, data: dict) -> None:
        p = self._file_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.chmod(p, 0o600)
        try:
            os.chmod(p.parent, 0o700)
        except OSError:
            pass

    # -- public API --------------------------------------------------------------
    def get(self, account: str) -> str | None:
        if self._resolve() == "keychain":
            try:
                out = self._sec("find-generic-password", "-a", account,
                                "-s", config.KEYCHAIN_SERVICE, "-w")
                return out.rstrip("\n")
            except Exception:
                return None
        return self._file_read().get(account)

    def set(self, account: str, secret: str) -> None:
        if self._resolve() == "keychain":
            self._sec("add-generic-password", "-a", account, "-s",
                      config.KEYCHAIN_SERVICE, "-w", secret, "-U")
            return
        data = self._file_read()
        data[account] = secret
        self._file_write(data)

    def delete(self, account: str) -> None:
        if self._resolve() == "keychain":
            try:
                self._sec("delete-generic-password", "-a", account, "-s", config.KEYCHAIN_SERVICE)
            except Exception:
                pass
            return
        data = self._file_read()
        data.pop(account, None)
        self._file_write(data)
