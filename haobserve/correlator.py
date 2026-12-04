"""Потоковое правило инцидента: метрика и журнал должны сойтись в одном окне.

Базовое правило смотрит только на долю ошибок. Правило HaObserve требует ещё
пачку журнальных ошибок в скользящем окне. Так отсекаются одиночный всплеск
метрики шлюза и посторонняя пачка строк, которая не сопровождается ростом
доли ошибок бизнес-операции.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class CorrelatorConfig:
    n_ticks: int = 1000
    requests_per_tick: int = 100
    baseline_error_ratio: float = 0.01
    incident_start: int = 600
    incident_end: int = 680
    incident_error_ratio: float = 0.22
    metric_blip_start: int = 200
    metric_blip_end: int = 210
    metric_blip_ratio: float = 0.15
    log_noise_start: int = 400
    log_noise_end: int = 420
    log_noise_count: int = 40
    metric_threshold: float = 0.05
    metric_consecutive: int = 3
    log_window: int = 15
    log_threshold: int = 30


@dataclass
class Detection:
    name: str
    first_fire: int | None
    delay: int | None
    false_episodes: int
    fires_inside_incident: int
    fires_outside_incident: int

    def as_dict(self) -> dict:
        return asdict(self)


def _ratio_series(cfg: CorrelatorConfig) -> tuple[list[float], list[int]]:
    ratios: list[float] = []
    log_errors: list[int] = []
    for tick in range(cfg.n_ticks):
        ratio = cfg.baseline_error_ratio
        if cfg.metric_blip_start <= tick < cfg.metric_blip_end:
            ratio = cfg.metric_blip_ratio
        if cfg.incident_start <= tick < cfg.incident_end:
            ratio = cfg.incident_error_ratio
        errors = int(round(ratio * cfg.requests_per_tick))
        # Журнал проводок не повторяет каждый всплеск метрики шлюза.
        # Всплеск метрики остаётся только в доле ошибок шлюза.
        if cfg.incident_start <= tick < cfg.incident_end:
            logs = errors
        elif cfg.log_noise_start <= tick < cfg.log_noise_end:
            logs = cfg.log_noise_count
        else:
            logs = int(round(cfg.baseline_error_ratio * cfg.requests_per_tick))
        ratios.append(ratio)
        log_errors.append(logs)
    return ratios, log_errors


def _episodes(fires: list[bool], incident: tuple[int, int]) -> tuple[int, int, int | None]:
    """Считает серии срабатываний вне инцидента и первое срабатывание внутри."""
    false_episodes = 0
    inside = 0
    first_inside: int | None = None
    in_false = False
    start, end = incident
    for tick, flag in enumerate(fires):
        if start <= tick < end:
            in_false = False
            if flag:
                inside += 1
                if first_inside is None:
                    first_inside = tick
            continue
        if flag and not in_false:
            false_episodes += 1
            in_false = True
        elif not flag:
            in_false = False
    return false_episodes, inside, first_inside


def detect(cfg: CorrelatorConfig | None = None) -> dict:
    cfg = cfg or CorrelatorConfig()
    ratios, logs = _ratio_series(cfg)
    metric_fires = [False] * cfg.n_ticks
    joint_fires = [False] * cfg.n_ticks
    streak = 0
    for tick, ratio in enumerate(ratios):
        if ratio >= cfg.metric_threshold:
            streak += 1
        else:
            streak = 0
        metric_on = streak >= cfg.metric_consecutive
        metric_fires[tick] = metric_on
        window_start = max(0, tick - cfg.log_window + 1)
        log_sum = sum(logs[window_start : tick + 1])
        joint_fires[tick] = metric_on and log_sum >= cfg.log_threshold

    incident = (cfg.incident_start, cfg.incident_end)
    results = []
    for name, fires in (("metric_only", metric_fires), ("haobserve_conjunction", joint_fires)):
        false_episodes, inside, first = _episodes(fires, incident)
        delay = None if first is None else first - cfg.incident_start
        outside = sum(1 for tick, flag in enumerate(fires) if flag and not (incident[0] <= tick < incident[1]))
        results.append(
            Detection(
                name=name,
                first_fire=first,
                delay=delay,
                false_episodes=false_episodes,
                fires_inside_incident=inside,
                fires_outside_incident=outside,
            )
        )
    return {
        "config": asdict(cfg),
        "detectors": [item.as_dict() for item in results],
    }
