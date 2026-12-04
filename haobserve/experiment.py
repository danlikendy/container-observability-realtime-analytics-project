"""Протокол главы 3. Запуск: python -m haobserve.experiment"""

from __future__ import annotations

import json
from pathlib import Path

from haobserve.correlator import detect
from haobserve.durability import Interval, simulate

ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = ROOT / "results" / "report.json"

N = 5000
MEMORY_CAPACITY = 400
SPOOL_CAPACITY = 800


def _scenario(name: str, backend: Interval | None, collector: Interval | None) -> dict:
    rows = []
    for mode, capacity in (
        ("sync", 0),
        ("memory", MEMORY_CAPACITY),
        ("haobserve", SPOOL_CAPACITY),
    ):
        result = simulate(
            mode=mode,
            n_events=N,
            capacity=capacity,
            backend_down=backend,
            collector_down=collector,
        )
        rows.append(result.as_dict())
    return {
        "name": name,
        "n_events": N,
        "backend_down": None if backend is None else [backend.start, backend.end],
        "collector_down": None if collector is None else [collector.start, collector.end],
        "memory_capacity": MEMORY_CAPACITY,
        "spool_capacity": SPOOL_CAPACITY,
        "modes": rows,
    }


def build_report() -> dict:
    overlapped = _scenario(
        "backend_outage_and_collector_crash",
        backend=Interval(1000, 2200),
        collector=Interval(1400, 1700),
    )
    crash_only = _scenario(
        "collector_crash_backend_healthy",
        backend=None,
        collector=Interval(2000, 2300),
    )
    return {
        "method": "HaObserve",
        "durability": [overlapped, crash_only],
        "correlation": detect(),
    }


def main() -> None:
    report = build_report()
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
