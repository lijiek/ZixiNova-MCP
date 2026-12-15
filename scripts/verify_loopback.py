"""Verification: local 127.0.0.1 loopback page round trip (no browser needed).

Starts the collect form and the display page, drives them with urllib like a
local browser would, and prints a JSON proof. Values used are throwaway.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request

from zixinova_mcp import loopback

result: dict = {}
urls: dict[str, str] = {}


def drive_collect() -> None:
    submitted = loopback.collect_credentials(
        title="verify", fields=[
            {"name": "password", "label": "password", "secret": True},
            {"name": "verification_code", "label": "code", "secret": False},
        ], timeout=15, open_browser=False,
        on_url=lambda u: urls.__setitem__("collect", u))
    result["collect_received_password"] = bool(submitted and submitted.get("password"))
    result["collect_received_code"] = submitted.get("verification_code") == "654321"


def drive_display() -> None:
    delivery = loopback.display_secret(
        title="shown once verify", secret="sk-verify-1234567890abcdef",
        timeout=15, open_browser=False,
        on_url=lambda u: urls.__setitem__("display", u))
    result["display_delivered"] = delivery["delivered"]


def fetch_and_post(url: str, fields: dict | None) -> tuple[int, str]:
    if fields is None:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.read().decode()
    data = urllib.parse.urlencode(fields).encode()
    with urllib.request.urlopen(url, data=data, timeout=5) as r:
        return r.status, r.read().decode()


def main() -> None:
    t1 = threading.Thread(target=drive_collect)
    t1.start()
    for _ in range(100):
        if "collect" in urls:
            break
        time.sleep(0.05)
    status, html = fetch_and_post(urls["collect"], None)
    result["collect_page_status"] = status
    result["collect_page_is_form"] = "<form method='POST'>" in html
    status2, _ = fetch_and_post(urls["collect"],
                                {"password": "throwaway-pw", "verification_code": "654321"})
    result["collect_post_status"] = status2
    t1.join(timeout=20)

    t2 = threading.Thread(target=drive_display)
    t2.start()
    for _ in range(100):
        if "display" in urls:
            break
        time.sleep(0.05)
    status3, html2 = fetch_and_post(urls["display"], None)
    result["display_page_status"] = status3
    result["display_page_shows_once_notice"] = "shown once" in html2
    t2.join(timeout=20)
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
