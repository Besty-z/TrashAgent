from collections.abc import Mapping

from ...core.observability import MetricsSink


class InMemoryMetricsSink:
    """轻量默认指标实现；后续替换为终端或远端指标后端无需改 core。"""

    def __init__(self) -> None:
        self._counters: dict[str, int] = {}
        self._gauges: dict[str, float] = {}

    @staticmethod
    def _key(name: str, tags: Mapping[str, str] | None) -> str:
        if not tags:
            return name
        suffix = ",".join(f"{key}={value}" for key, value in sorted(tags.items()))
        return f"{name}{{{suffix}}}"

    def increment(
        self,
        name: str,
        *,
        value: int = 1,
        tags: Mapping[str, str] | None = None,
    ) -> None:
        key = self._key(name, tags)
        self._counters[key] = self._counters.get(key, 0) + value

    def gauge(
        self,
        name: str,
        value: float,
        *,
        tags: Mapping[str, str] | None = None,
    ) -> None:
        self._gauges[self._key(name, tags)] = value

    def snapshot(self) -> dict[str, float]:
        return {**self._counters, **self._gauges}
