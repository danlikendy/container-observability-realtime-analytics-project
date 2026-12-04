"""Платёжный шлюз. Ходит в сервис проводок и не пишет полный номер карты."""

from __future__ import annotations

import os
from urllib.error import URLError

from haobserve.services.common import App, Counter, post_json

LEDGER_URL = os.environ.get("LEDGER_URL", "http://127.0.0.1:8081/api/postings")


def router(path: str, method: str, body: dict | None) -> tuple[int, dict]:
    del method
    if path != "/api/payments":
        return 404, {"error": "not_found"}
    payload = body or {}
    account = str(payload.get("account", "")).strip()
    amount = int(payload.get("amount", 0) or 0)
    if not account or amount <= 0:
        return 400, {"error": "bad_request"}
    # Номер карты в теле запроса маскируется общим журналом. В проводку он не уходит.
    try:
        status, response = post_json(LEDGER_URL, {"account": account, "amount": amount})
    except URLError as exc:
        return 504, {"error": "ledger_timeout", "detail": str(exc.reason)}
    if status != 200:
        return status, response
    return 200, {"payment": "accepted", "account": account, "amount": amount}


class GatewayHandler(App):
    service_name = "gateway"
    counter = Counter()
    router = staticmethod(router)


def main() -> None:
    from http.server import ThreadingHTTPServer

    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8080"))
    ThreadingHTTPServer((host, port), GatewayHandler).serve_forever()


if __name__ == "__main__":
    main()
