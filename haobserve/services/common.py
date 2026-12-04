"""Общие куски двух сервисов: JSON-журнал, маска номера карты, счётчики."""

from __future__ import annotations

import json
import re
import time
from http.server import BaseHTTPRequestHandler
from typing import Callable
from urllib.request import Request, urlopen

PAN_RE = re.compile(r"\b(\d{6})\d{6}(\d{4})\b")


def mask_pan(text: str) -> str:
    """Оставляет BIN и последние 4 цифры. Полный номер в журнал не пишется."""
    return PAN_RE.sub(r"\1******\2", text)


class Counter:
    def __init__(self) -> None:
        self.requests = 0
        self.errors = 0

    def prometheus(self, service: str) -> str:
        return (
            "# HELP haobserve_requests_total Принятые запросы.\n"
            "# TYPE haobserve_requests_total counter\n"
            f'haobserve_requests_total{{service="{service}"}} {self.requests}\n'
            "# HELP haobserve_errors_total Ответы с ошибкой бизнес-операции.\n"
            "# TYPE haobserve_errors_total counter\n"
            f'haobserve_errors_total{{service="{service}"}} {self.errors}\n'
        )


def log_event(service: str, **fields: object) -> None:
    payload = {"ts": time.time(), "service": service, **fields}
    line = mask_pan(json.dumps(payload, ensure_ascii=False))
    print(line, flush=True)


def post_json(url: str, body: dict, timeout: float = 2.0) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8")
    request = Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=timeout) as response:
        raw = response.read().decode("utf-8")
        return response.status, json.loads(raw) if raw else {}


class App(BaseHTTPRequestHandler):
    service_name = "app"
    counter = Counter()
    router: Callable[[str, str, dict | None], tuple[int, dict]]

    def log_message(self, fmt: str, *args) -> None:
        return

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw else {}

    def _send(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/metrics":
            body = type(self).counter.prometheus(type(self).service_name).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/health":
            self._send(200, {"status": "ok", "service": type(self).service_name})
            return
        self._send(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        body = self._read_json()
        status, payload = type(self).router(self.path, "POST", body)
        kind = "ok" if status < 400 else "error"
        type(self).counter.requests += 1
        if status >= 400:
            type(self).counter.errors += 1
        log_event(
            type(self).service_name,
            path=self.path,
            status=status,
            level="error" if status >= 400 else "info",
            kind=kind,
            body=body,
        )
        self._send(status, payload)
