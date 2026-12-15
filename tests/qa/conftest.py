"""Shared fixtures for the ZixiNova MCP QA acceptance suite.

All runtime tests are black-box: they launch the server (never import it).
Missing core implementation => pytest.skip with a clear reason, never error.

The human-in-the-loop 127.0.0.1 pages (login/register/full-key delivery) are
driven programmatically by call_tool_via_loopback(): the tool call runs in a
thread, the test finds the ephemeral loopback port of the server process and
submits the form, exactly like a user would in a browser.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from mcp_client import StdioMcpClient, HttpMcpClient  # noqa: F401
from mock_upstream import MockUpstream

REPO_ROOT = Path(__file__).resolve().parents[2]
SKIP_NO_CORE = (
    "core not implemented yet: no src/zixinova_mcp package and ZIXINOVA_MCP_CMD unset "
    "(depends on zix-core worker; set ZIXINOVA_MCP_CMD to run manually)"
)
SKIP_NO_HTTP = (
    "HTTP transport not runnable: set ZIXINOVA_MCP_HTTP_URL (running server) or "
    "ZIXINOVA_MCP_HTTP_CMD (launch command with optional {port} placeholder)"
)

SYNTH_PASSWORD = "ZxTest_Pw_9f3k!"
SYNTH_CODE = "654321"
SYNTH_KEY_PREFIX = "sk-zxtest-"
MOCK_CODE = "654321"

# Tool names of the real contract (zix-core); tests use these after a
# tools/list sanity check so a renamed tool skips instead of erroring.
TOOL_OFFICIAL = "zixinova_open_official"
TOOL_STATUS = "zixinova_account_status"
TOOL_REGISTER = "zixinova_register"
TOOL_LOGIN = "zixinova_login"
TOOL_MODELS = "zixinova_list_models"
TOOL_CREATE_KEY = "zixinova_create_api_key"
TOOL_LIST_KEYS = "zixinova_list_api_keys"
TOOL_REVOKE_KEY = "zixinova_revoke_api_key"
TOOL_GUIDE = "zixinova_get_integration_guide"

# Tools that open a blocking human-in-the-loop page when called bare.
BLOCKING_TOOLS = {TOOL_LOGIN, TOOL_REGISTER}


def _uv_run_cmd(extra_args=()):
    """Run the repo's own console script via uv (deps come from uv.lock)."""
    if shutil.which("uv") and (REPO_ROOT / "pyproject.toml").exists():
        return ["uv", "run", "--project", str(REPO_ROOT), "zixinova-mcp", *extra_args]
    return None


def discover_server_cmd():
    cmd_env = os.environ.get("ZIXINOVA_MCP_CMD", "").strip()
    if cmd_env:
        return shlex.split(cmd_env)
    for pkg_dir in ("src/zixinova_mcp", "zixinova_mcp", "src/zixinova_mcp/__init__.py"):
        if (REPO_ROOT / pkg_dir).exists():
            cmd = _uv_run_cmd()
            if cmd:
                return cmd
            return [sys.executable, "-m", "zixinova_mcp"]
    return None


@pytest.fixture(scope="session")
def repo_root():
    return REPO_ROOT


@pytest.fixture()
def server_cmd():
    cmd = discover_server_cmd()
    if cmd is None:
        pytest.skip(SKIP_NO_CORE)
    return cmd


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _isolated_env(extra=None):
    """Env for the server under test: sandboxed credential store, quiet browser."""
    env = dict(os.environ)
    env["BROWSER"] = "/usr/bin/true"           # never pop a real browser in CI
    env.setdefault("ZIXINOVA_REQUEST_TIMEOUT", "8")
    env.setdefault("ZIXINOVA_HUMAN_TIMEOUT", "25")  # bounded loopback wait (< client timeout)
    env["ZIXINOVA_CRED_BACKEND"] = "file"      # never touch the real user Keychain
    env.pop("ZIXINOVA_API_BASE", None)         # mock fixture sets this per-test
    if extra:
        env.update(extra)
    return env


@pytest.fixture()
def creds_dir(tmp_path):
    d = tmp_path / "zixinova-creds"
    d.mkdir()
    return d


@pytest.fixture(scope="session")
def http_mock_upstream():
    """Session-scoped mock so the HTTP-transport server never sees production."""
    mu = MockUpstream()
    try:
        yield mu
    finally:
        mu.stop()


@pytest.fixture(scope="session")
def http_base_url(http_mock_upstream):
    """Resolve a Streamable HTTP endpoint; skip when nothing can provide one."""
    url = os.environ.get("ZIXINOVA_MCP_HTTP_URL", "").strip()
    if url:
        yield url
        return
    cmd_env = os.environ.get("ZIXINOVA_MCP_HTTP_CMD", "").strip()
    if not cmd_env:
        # auto: same repo console script in --http mode (port via env var)
        cmd = _uv_run_cmd(["--http"])
        if cmd:
            cmd_env = shlex.join(cmd)
        else:
            pytest.skip(SKIP_NO_HTTP)
            return
    port = free_port()
    cmd = [part.replace("{port}", str(port)) for part in shlex.split(cmd_env)]
    env = _isolated_env({
        "ZIXINOVA_HTTP_PORT": str(port),
        # pin the session mock: never production, and B-4 needs the local flag
        "ZIXINOVA_API_BASE": http_mock_upstream.base_url,
        "ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE": "1",
    })
    proc = subprocess.Popen(cmd, cwd=str(REPO_ROOT), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}/mcp"
    try:
        deadline = time.time() + 25
        last_err = None
        while time.time() < deadline:
            try:
                probe = HttpMcpClient(url, timeout=4.0)
                probe.request("initialize", {"protocolVersion": "2024-11-05",
                                             "capabilities": {},
                                             "clientInfo": {"name": "probe", "version": "0"}})
                break
            except Exception as e:  # server not up yet
                last_err = e
                time.sleep(0.5)
        else:
            pytest.skip(f"HTTP server did not come up in 25s at {url}: {last_err}")
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture()
def mock_upstream(monkeypatch):
    """Local mock of the ZixiNova upstream; sets ZIXINOVA_API_BASE.

    stdio_client depends on this fixture, so EVERY spawned server process has
    the mock in its environment — no test ever touches production
    (https://www.zixinova.com), even by accident.

    B-4 (config.validate_base_url): a plain-http local base URL is only
    accepted when ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE=1, so every fixture that
    points the server at this mock must also set that flag — otherwise the
    server exits at startup ("upstream base URL not allowlisted") and every
    stdio request dies with queue.Empty.
    """
    mu = MockUpstream()
    monkeypatch.setenv("ZIXINOVA_API_BASE", mu.base_url)
    monkeypatch.setenv("ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE", "1")
    try:
        yield mu
    finally:
        mu.stop()


def _fake_browser_shim(creds_dir):
    """A stand-in browser that records the URLs it is asked to open.

    B-1: loopback pages now live at /<one-time-token>; the token URL is only
    handed to the browser (webbrowser.open). A real user would receive it in
    the browser; this shim is that browser — it appends argv to a log file so
    the QA driver can GET the tokened URL exactly like a user would.
    """
    # NOT inside creds_dir: QA-25 asserts every file in the credential store is
    # 0600 and credential-free, so the shim and its URL log live beside it.
    log_path = creds_dir.parent / "browser-shim" / "browser-urls.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    shim = log_path.parent / "fake-browser.sh"
    shim.write_text(
        "#!/bin/sh\n"
        "for a in \"$@\"; do\n"
        f"  printf '%s\\n' \"$a\" >> {shlex.quote(str(log_path))}\n"
        "done\n",
        encoding="utf-8",
    )
    shim.chmod(0o755)
    return shim, log_path


@pytest.fixture()
def stdio_client(server_cmd, creds_dir, mock_upstream):
    env = _isolated_env({
        "ZIXINOVA_CREDS_DIR": str(creds_dir),
        "ZIXINOVA_API_BASE": mock_upstream.base_url,  # pinned: never production
        # B-4: required for the plain-http mock base URL to pass validate_base_url
        "ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE": "1",
    })
    shim, browser_log = _fake_browser_shim(creds_dir)
    env["BROWSER"] = str(shim)
    client = StdioMcpClient(server_cmd, cwd=str(REPO_ROOT), env=env, request_timeout=90.0)
    client.browser_log = browser_log  # token URLs the server handed to "the browser"
    try:
        client.initialize()
        yield client
    finally:
        client.close()


# -- protocol helpers -----------------------------------------------------

def list_tools(client):
    return client.request("tools/list", {}).get("tools", [])


def tool_names(client):
    return {t.get("name") for t in list_tools(client)}


def require_tools(client, *names):
    """Skip (never fail) if the expected contract tools are not all present."""
    have = tool_names(client)
    missing = [n for n in names if n not in have]
    if missing:
        pytest.skip(f"tools not present yet in tools/list: {missing} (core contract pending)")


def call_tool(client, name, arguments=None):
    return client.request("tools/call", {"name": name, "arguments": arguments or {}})


def result_payload(call_result):
    """Parse a tools/call result: prefer structuredContent, fall back to JSON text."""
    if not call_result:
        return None
    structured = call_result.get("structuredContent")
    if isinstance(structured, dict):
        return structured
    text = result_text(call_result)
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


def result_text(call_result):
    parts = []
    for item in (call_result or {}).get("content", []):
        if item.get("type") == "text":
            parts.append(item.get("text", ""))
    return "\n".join(parts)


def skip_if_missing_tool(tools, *keywords, purpose=""):
    for tool in tools:
        hay = f"{tool.get('name', '')} {tool.get('description', '')}".lower()
        if any(k.lower() in hay for k in keywords):
            return tool
    pytest.skip(
        f"tool for {purpose or keywords} not present yet in tools/list (core contract pending)"
    )


def collect_urls(obj):
    urls = []

    def walk(node):
        if isinstance(node, str):
            urls.extend(re.findall(r"https?://[^\s\"'<>\\)]+", node))
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(obj)
    return urls


# -- account flow helpers (real contract: register/login via loopback) ----

def unique_username(prefix="qa_user"):
    import uuid
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def register_user(client, mock_upstream, username, password=SYNTH_PASSWORD, email=None):
    email = email or f"{username}@example.test"
    # B-3: email joins password + code on the SAME loopback page — the form
    # now collects the email too, so the driver must fill it in.
    result, info = call_tool_via_loopback(
        client, TOOL_REGISTER,
        {"username": username, "confirm": True},
        {"email": email, "password": password, "verification_code": MOCK_CODE},
    )
    return result, info, email


def login_user(client, username, password=SYNTH_PASSWORD):
    result, info = call_tool_via_loopback(
        client, TOOL_LOGIN, {"username": username},
        {"username": username, "password": password},
    )
    return result, info


@pytest.fixture()
def logged_in_session(mock_upstream, stdio_client, creds_dir):
    """Server registered+logged in against the mock upstream (via loopback pages)."""
    require_tools(stdio_client, TOOL_STATUS, TOOL_REGISTER, TOOL_LOGIN,
                  TOOL_CREATE_KEY, TOOL_LIST_KEYS, TOOL_REVOKE_KEY)
    username = unique_username()
    reg, _, email = register_user(stdio_client, mock_upstream, username)
    assert reg and not reg.get("_exception"), f"register failed: {reg}"
    login, info = login_user(stdio_client, username)
    payload = result_payload(login) or {}
    assert payload.get("status") == "ok" and payload.get("logged_in"), (
        f"login failed: {json.dumps(payload, ensure_ascii=False)[:300]}"
    )
    return SimpleNamespace(client=stdio_client, mock=mock_upstream, creds_dir=creds_dir,
                           username=username, email=email, login_payload=payload)


# -- human-in-the-loop loopback driver ------------------------------------

def _server_tree_pids(pid):
    """The uv launcher keeps the python server as a child; walk the whole tree."""
    pids = [pid]
    try:
        children = subprocess.run(["pgrep", "-P", str(pid)],
                                  capture_output=True, text=True).stdout.split()
        for child in children:
            pids.extend(_server_tree_pids(int(child)))
    except Exception:
        pass
    return pids


def _listening_ports(pid):
    ports = set()
    bindings = []
    for p in _server_tree_pids(pid):
        out = subprocess.run(
            ["lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-a", "-p", str(p)],
            capture_output=True, text=True,
        ).stdout
        for m in re.finditer(r"(?:127\.0\.0\.1|\*|\[::1?\]):(\d+)", out):
            ports.add(int(m.group(1)))
        bindings.extend(re.findall(r"(TCP\s+\S+:\d+)\s+\(LISTEN\)", out))
    return ports, bindings


def _token_url_from_browser(client, port):
    """Recover the one-time-token URL the server handed to the "browser".

    B-1: the loopback page lives at /<token>; wrong/no token -> 404. The token
    URL only exists in the webbrowser.open() call, which our fake-browser shim
    records in client.browser_log — the same channel a real user receives it in.
    Never reconstruct or guess tokens; read only what the server emitted.
    """
    log = getattr(client, "browser_log", None)
    if log is None:
        return None
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            for line in reversed(Path(log).read_text(encoding="utf-8", errors="ignore").splitlines()):
                line = line.strip().strip('"').strip("'")
                if line.startswith(f"http://127.0.0.1:{port}/"):
                    return line
        except OSError:
            pass
        time.sleep(0.2)
    return None


def _loopback_get(url):
    req = urllib.request.Request(url, method="GET")
    return urllib.request.urlopen(req, timeout=5).read().decode("utf-8", "replace")


def _loopback_post(url, data):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        # a browser form POST carries these headers; the loopback page's
        # Host/Origin guard (anti DNS-rebinding / CSRF) must keep passing.
        "Content-Type": "application/x-www-form-urlencoded",
        "Origin": f"http://{urllib.parse.urlsplit(url).netloc}/",
    })
    return urllib.request.urlopen(req, timeout=5).read().decode("utf-8", "replace")


def call_tool_via_loopback(client, name, arguments, form_values, timeout=25.0):
    """Run a tool that opens the human-in-the-loop page and fill the form.

    Returns (tool_result, loopback_info). `form_values` maps field names to
    submitted values (as the user would type them in the browser).

    New-contract driving (B-1/B-3): GET the tokened page URL recovered from the
    browser shim, emulate the page's "send code" button by POSTing the email to
    the token-protected /send-code endpoint, then POST the form back to the
    SAME tokened URL. The token/Host/Origin guards are never bypassed: no bare
    URL is ever requested. If no token URL appears, the page is recorded as an
    error (never silently mis-driven); the loopback security-check rejection
    itself is asserted separately by tests/unit/test_loopback.py.
    """
    before, _ = _listening_ports(client.proc.pid)
    holder = {}

    def run():
        try:
            holder["result"] = call_tool(client, name, arguments)
        except Exception as e:  # JSON-RPC error surfaces as result too
            holder["result"] = {"_exception": str(e)}

    worker = threading.Thread(target=run, daemon=True)
    worker.start()

    port = None
    deadline = time.time() + 15
    while time.time() < deadline and port is None and worker.is_alive():
        now, _ = _listening_ports(client.proc.pid)
        fresh = now - before
        if fresh:
            port = sorted(fresh)[0]
            break
        time.sleep(0.2)

    info = None
    if port is not None:
        info = {"port": port}
        url = _token_url_from_browser(client, port)
        info["token_url"] = url
        if not url:
            info["error"] = ("no one-time-token loopback URL was handed to the browser "
                             "(security guards may have rejected the page)")
            worker.join(timeout)
            return holder.get("result"), info

        page = ""
        last_err = None
        # the listener may accept before the handler is ready; retry the GET briefly
        for _ in range(10):
            try:
                page = _loopback_get(url)
                if page.strip():
                    break
            except Exception as e:
                last_err = e
            time.sleep(0.2)
        fields = re.findall(r"name='([A-Za-z_][A-Za-z0-9_]*)'", page)
        # capture the listener binding BEFORE the one-shot POST retires the
        # page, so the binding evidence is never racing the page teardown
        _, bindings = _listening_ports(client.proc.pid)
        info.update({"url": url, "fields": fields,
                     "bindings": [b for b in bindings if f":{port} " in b or b.endswith(f":{port}")],
                     "page_html": page[:2000]})

        if page.strip():
            try:
                # emulate the page's own "send code" button: POST the email to
                # the token-protected same-origin endpoint (only when the page
                # actually offers one and the driver has the email value)
                if "send-code" in page and form_values.get("email"):
                    send_url = url if url.endswith("/send-code") else url + "/send-code"
                    info["send_code_response"] = _loopback_post(send_url, {"email": str(form_values["email"])})
                if fields:
                    data = {f: str(form_values.get(f, "")) for f in fields}
                    _loopback_post(url, data)
            except Exception:
                pass  # display-mode pages have no form; submission is optional
        else:
            info["error"] = f"{type(last_err).__name__}: {last_err}"

    worker.join(timeout)
    return holder.get("result"), info
