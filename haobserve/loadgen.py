"""Короткий прогон шлюза. Нужен живой ledger на LEDGER_URL шлюза."""

from __future__ import annotations

import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

URL = os.environ.get("GATEWAY_URL", "http://127.0.0.1:8080/api/payments")
N = int(os.environ.get("N", "30"))


def main() -> None:
    ok = 0
    failed = 0
    for i in range(N):
        body = json.dumps(
            {
                "account": "40702810" + f"{i % 5:012d}",
                "amount": 10,
                "card": "2202201234567890",
            }
        ).encode("utf-8")
        request = Request(URL, data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(request, timeout=3) as response:
                raw = response.read()
                status = response.status
        except HTTPError as exc:
            raw = exc.read()
            status = exc.code
        if status < 400:
            ok += 1
        else:
            failed += 1
        if i == 0:
            print(raw.decode("utf-8"))
    print(json.dumps({"ok": ok, "http_error_status": failed, "sent": N}, ensure_ascii=False))


if __name__ == "__main__":
    main()
