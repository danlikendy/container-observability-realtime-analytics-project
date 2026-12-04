"""Дискретная модель пути телеметрии.

Сравниваются три контура на одном потоке записей:

* sync — приложение отдаёт запись только если коллектор и приёмник живы, иначе теряет её;
* memory — очередь в памяти коллектора, ёмкость C; гибель процесса обнуляет очередь,
  а пока процесса нет, вход закрыт;
* haobserve — журнал приложения на диске (spool) живёт отдельно от процесса коллектора.
  Коллектор вычитывает журнал, когда сам работает и приёмник доступен.
  Переполнение журнала — единственный штатный сброс.

Модель не заменяет OpenTelemetry Collector. Она фиксирует протокол сравнения,
который описан в главе 2: где лежит буфер и переживает ли он гибель процесса.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Interval:
    start: int
    end: int

    def contains(self, tick: int) -> bool:
        return self.start <= tick < self.end


@dataclass
class DurabilityResult:
    mode: str
    emitted: int
    delivered: int
    dropped_ingress: int
    dropped_overflow: int
    wiped: int
    left_in_buffer: int
    capacity: int

    @property
    def loss_ratio(self) -> float:
        lost = self.emitted - self.delivered - self.left_in_buffer
        return lost / self.emitted if self.emitted else 0.0

    def as_dict(self) -> dict:
        data = asdict(self)
        data["loss_ratio"] = round(self.loss_ratio, 6)
        data["lost"] = self.emitted - self.delivered - self.left_in_buffer
        return data


def simulate(
    mode: str,
    n_events: int,
    capacity: int,
    backend_down: Interval | None,
    collector_down: Interval | None,
) -> DurabilityResult:
    if mode not in {"sync", "memory", "haobserve"}:
        raise ValueError(mode)

    queue: list[int] = []
    delivered = 0
    dropped_ingress = 0
    dropped_overflow = 0
    wiped = 0
    collector_was_up = True

    for tick in range(n_events):
        collector_up = not (collector_down and collector_down.contains(tick))
        backend_up = not (backend_down and backend_down.contains(tick))

        if mode == "memory" and collector_was_up and not collector_up:
            wiped += len(queue)
            queue.clear()
        collector_was_up = collector_up

        # Сначала вычитываем уже принятое, потом решаем судьбу текущей записи.
        if collector_up and backend_up and queue:
            delivered += len(queue)
            queue.clear()

        if mode == "sync":
            if collector_up and backend_up:
                delivered += 1
            else:
                dropped_ingress += 1
            continue

        path_open = collector_up and backend_up
        if mode == "memory" and not collector_up:
            dropped_ingress += 1
        elif path_open:
            delivered += 1
        elif len(queue) >= capacity:
            dropped_overflow += 1
        else:
            queue.append(tick)

    emitted = n_events
    accounted = delivered + dropped_ingress + dropped_overflow + wiped + len(queue)
    if accounted != emitted:
        raise RuntimeError(f"баланс событий нарушен: {accounted} != {emitted}")

    return DurabilityResult(
        mode=mode,
        emitted=emitted,
        delivered=delivered,
        dropped_ingress=dropped_ingress,
        dropped_overflow=dropped_overflow,
        wiped=wiped,
        left_in_buffer=len(queue),
        capacity=capacity,
    )
