"""Minimal black-box MCP clients used by the QA acceptance suite.

Speaks JSON-RPC 2.0 only; never imports the server implementation.
- StdioMcpClient: newline-delimited JSON over a subprocess (MCP stdio transport).
- HttpMcpClient:  Streamable HTTP transport (POST JSON-RPC, handles JSON and
  text/event-stream responses, tracks Mcp-Session-Id).
"""
from __future__ import annotations

import json
import queue
import subprocess
import threading
import time
import urllib.error
import urllib.request


class JsonRpcError(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(f"JSON-RPC error {code}: {message}")
        self.code = code
        self.message = message
        self.data = data


class StdioMcpClient:
    """Launch the server as a subprocess and talk MCP over stdio."""

    def __init__(self, cmd, cwd=None, env=None, request_timeout=30.0):
        self.request_timeout = request_timeout
        self._next_id = 0
        self._notifications = queue.Queue()
        # set by the conftest stdio fixture: path to the fake-browser URL log
        # (the one-time-token loopback URL is only handed to the "browser")
        self.browser_log = None
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=cwd,
            env=env,
            text=True,
            bufsize=1,
        )
        assert self.proc.stdin and self.proc.stdout and self.proc.stderr
        self._responses = queue.Queue()
        self._stderr_lines = []
        self._pump_threads = [
            threading.Thread(target=self._pump_stdout, daemon=True),
            threading.Thread(target=self._pump_stderr, daemon=True),
        ]
        for t in self._pump_threads:
            t.start()

    # -- pumping ---------------------------------------------------------
    def _pump_stdout(self):
        for line in self.proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(msg, dict) and msg.get("id") is not None:
                self._responses.put(msg)
            else:
                self._notifications.put(msg)

    def _pump_stderr(self):
        for line in self.proc.stderr:
            self._stderr_lines.append(line.rstrip("\n"))

    # -- protocol --------------------------------------------------------
    def request(self, method, params=None, timeout=None):
        self._next_id += 1
        rid = self._next_id
        payload = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            payload["params"] = params
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()
        deadline = time.monotonic() + (timeout or self.request_timeout)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"no response for {method!r} within {timeout or self.request_timeout}s")
            msg = self._responses.get(timeout=remaining)
            if msg.get("id") != rid:
                self._notifications.put(msg)
                continue
            if "error" in msg:
                err = msg["error"]
                raise JsonRpcError(err.get("code"), err.get("message"), err.get("data"))
            return msg.get("result")

    def notify(self, method, params=None):
        payload = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()

    def initialize(self, client_name="zixinova-qa"):
        result = self.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": client_name, "version": "1.0.0"},
            },
        )
        self.notify("notifications/initialized")
        return result

    def stderr_text(self):
        return "\n".join(self._stderr_lines)

    def close(self, timeout=5.0):
        try:
            if self.proc.stdin and not self.proc.stdin.closed:
                self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.terminate()
            self.proc.wait(timeout=timeout)
        except Exception:
            self.proc.kill()
        return self.stderr_text()


class HttpMcpClient:
    """Streamable HTTP transport: POST JSON-RPC to the MCP endpoint."""

    def __init__(self, url, timeout=30.0, client_name="zixinova-qa"):
        self.url = url
        self.timeout = timeout
        self.session_id = None
        self.client_name = client_name
        self.last_http_status = None

    def _post(self, payload, timeout=None):
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                self.last_http_status = resp.status
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self.session_id = sid
                raw = resp.read().decode("utf-8", errors="replace")
                ctype = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            self.last_http_status = e.code
            raw = e.read().decode("utf-8", errors="replace")
            ctype = e.headers.get("Content-Type", "") if e.headers else ""
        return raw, ctype

    @staticmethod
    def _parse_body(raw, ctype):
        if "text/event-stream" in ctype:
            for line in raw.splitlines():
                line = line.strip()
                if line.startswith("data:"):
                    data = line[len("data:"):].strip()
                    if data and data != "[DONE]":
                        try:
                            return json.loads(data)
                        except json.JSONDecodeError:
                            continue
            return None
        if not raw.strip():
            return None
        return json.loads(raw)

    def request(self, method, params=None, timeout=None):
        self._next_id = getattr(self, "_next_id", 0) + 1
        payload = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            payload["params"] = params
        raw, ctype = self._post(payload, timeout=timeout)
        msg = self._parse_body(raw, ctype)
        if msg is None:
            return None
        if "error" in msg:
            err = msg["error"]
            raise JsonRpcError(err.get("code"), err.get("message"), err.get("data"))
        return msg.get("result")

    def initialize(self):
        result = self.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": self.client_name, "version": "1.0.0"},
            },
        )
        # notifications need no response body; tolerate 202 empty
        try:
            self.request("notifications/initialized")
        except Exception:
            pass
        return result

    def close(self):
        return None
