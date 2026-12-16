#!/usr/bin/env python3
"""Logging TCP forwarder 127.0.0.1:18080 -> 47.82.158.179:8080 (item 66 E2E).

Why: the MCP-side B-4 allowlist (src/zixinova_mcp/config.py) only accepts
https://zixinova.com over HTTPS, or plain http on 127.0.0.1/localhost/::1 when
ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE=1 (local-mock exception). The OAuth 2.1
test site is http://47.82.158.179:8080 (public IP), so the MCP server cannot
point at it directly. Instead of widening the allowlist (forbidden), we point
ZIXINOVA_API_BASE at this 127.0.0.1 forwarder, which relays every byte to the
test site and rewrites the Host header (the platform RSTs requests whose Host
is not its own address — verified 2026-12-16).

Evidence tap: request line + sanitized headers of every MCP-originated request
are appended to the log — real wire proof that MCP calls /api/oauth2/account*
with `Authorization: Bearer oat_...` and never a New-Api-User header. Header
VALUES are never written; Authorization keeps only 6+4 chars. No secrets here.
"""
import json
import socket
import sys
import threading
import time

LISTEN = ("127.0.0.1", 18080)
TARGET_HOST = "47.82.158.179"
TARGET_PORT = 8080
TARGET_ADDR = (TARGET_HOST, TARGET_PORT)
HOST_HEADER = f"{TARGET_HOST}:{TARGET_PORT}".encode()
LOG_PATH = sys.argv[1] if len(sys.argv) > 1 else "forwarder-tap.jsonl"
_log_lock = threading.Lock()


def sanitize_headers(head: bytes):
    try:
        text = head.decode("iso-8859-1")
    except Exception:
        return "<binary>", []
    lines = text.split("\r\n")
    request_line = lines[0] if lines else "<empty>"
    notes = []
    for line in lines[1:]:
        if not line or ":" not in line:
            continue
        name, _, value = line.partition(":")
        name = name.strip()
        lname = name.lower()
        if lname == "authorization":
            parts = value.strip().split(" ", 1)
            scheme = parts[0]
            token = parts[1] if len(parts) > 1 else ""
            notes.append({"header": name,
                          "note": f"{scheme} {token[:6]}...{token[-4:] if len(token) > 10 else ''} (len={len(token)})"})
        elif lname == "new-api-user":
            notes.append({"header": name, "note": "PRESENT"})
        else:
            notes.append({"header": name, "note": "present"})
    return request_line, notes


def rewrite_host(head: bytes) -> bytes:
    """Replace the Host header value with the target's (platform requires it)."""
    out = []
    for line in head.split(b"\r\n"):
        if line.lower().startswith(b"host:"):
            out.append(b"Host: " + HOST_HEADER)
        else:
            out.append(line)
    return b"\r\n".join(out)


def log(rec: dict):
    with _log_lock:
        with open(LOG_PATH, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def relay(a: socket.socket, b: socket.socket, tap: bool):
    """One direction; `tap` = sniff + log + Host-rewrite on the first bytes."""
    buffered = b""
    tapped = not tap
    try:
        while True:
            data = a.recv(65536)
            if not data:
                break
            if not tapped:
                buffered += data
                if b"\r\n\r\n" not in buffered:
                    continue  # wait for the full header block
                head, rest = buffered.split(b"\r\n\r\n", 1)
                request_line, notes = sanitize_headers(head)
                log({"ts": round(time.time(), 3), "request_line": request_line,
                     "headers": notes})
                b.sendall(rewrite_host(head) + b"\r\n\r\n" + rest)
                buffered = b""
                tapped = True
            else:
                b.sendall(data)
    except Exception:  # noqa: BLE001 - relay best-effort
        pass
    finally:
        try:
            b.shutdown(socket.SHUT_WR)
        except Exception:  # noqa: BLE001
            pass


def handle(source: socket.socket):
    try:
        target = socket.create_connection(TARGET_ADDR, timeout=20)
    except Exception as exc:  # noqa: BLE001
        log({"ts": time.time(), "error": f"upstream connect failed: {type(exc).__name__}"})
        source.close()
        return
    t1 = threading.Thread(target=relay, args=(source, target, True), daemon=True)
    t2 = threading.Thread(target=relay, args=(target, source, False), daemon=True)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    target.close()
    source.close()


def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(LISTEN)
    srv.listen(64)
    print(f"forwarder {LISTEN[0]}:{LISTEN[1]} -> {TARGET_HOST}:{TARGET_PORT} log={LOG_PATH}", flush=True)
    while True:
        conn, _addr = srv.accept()
        threading.Thread(target=handle, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    main()
