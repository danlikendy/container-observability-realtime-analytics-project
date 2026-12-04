"""Сервис проводок. Хранит остаток в памяти стенда, не в банке."""

from __future__ import annotations

import os

from haobserve.services.common import App, Counter

LEDGER: dict[str, int] = {}
FAIL_EVERY = int(os.environ.get("LEDGER_FAIL_EVERY", "0") or 0)
CALLS = {"n": 0}


def router(path: str, method: str, body: dict | None) -> tuple[int, dict]:
    del method
    if path != "/api/postings":
        return 404, {"error": "not_found"}
    account = str((body or {}).get("account", "")).strip()
    amount = int((body or {}).get("amount", 0))
    if not account or amount <= 0:
        return 400, {"error": "bad_request"}
    CALLS["n"] += 1
    if FAIL_EVERY and CALLS["n"] % FAIL_EVERY == 0:
        return 503, {"error": "ledger_unavailable"}
    # Стартовый остаток стенда, чтобы демонстрация не упиралась в пустой счёт.
    balance = LEDGER.setdefault(account, 1_000_000)
    if balance < amount:
        return 422, {"error": "insufficient_funds", "account": account}
    LEDGER[account] = balance - amount
    return 200, {"account": account, "balance": LEDGER[account]}


class LedgerHandler(App):
    service_name = "ledger"
    counter = Counter()
    router = staticmethod(router)


def main() -> None:
    from http.server import ThreadingHTTPServer

    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8081"))
    ThreadingHTTPServer((host, port), LedgerHandler).serve_forever()


if __name__ == "__main__":
    main()
