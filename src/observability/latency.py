from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from statistics import median


@dataclass(slots=True)
class LatencySnapshot:
    stage: str
    p50_ms: float
    p95_ms: float
    p99_ms: float
    samples: int


class LatencyCollector:
    """Collects latency metrics for staged pipeline checkpoints."""

    def __init__(self, window_size: int = 5000) -> None:
        self._window_size = window_size
        self._buffers: dict[str, deque[float]] = {}

    def observe(self, stage: str, value_ms: float) -> None:
        if value_ms < 0:
            return
        buf = self._buffers.setdefault(stage, deque(maxlen=self._window_size))
        buf.append(value_ms)

    def snapshot(self) -> list[LatencySnapshot]:
        result: list[LatencySnapshot] = []
        for stage, buf in self._buffers.items():
            if not buf:
                continue
            sorted_values = sorted(buf)
            n = len(sorted_values)

            def pct(p: float) -> float:
                if n == 1:
                    return float(sorted_values[0])
                rank = min(n - 1, max(0, int(round((p / 100.0) * (n - 1)))))
                return float(sorted_values[rank])

            result.append(
                LatencySnapshot(
                    stage=stage,
                    p50_ms=float(median(sorted_values)),
                    p95_ms=pct(95),
                    p99_ms=pct(99),
                    samples=n,
                )
            )
        return result
