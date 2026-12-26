from collections.abc import Callable

import pytest

from trash_agent.adapters.observability.metrics import InMemoryMetricsSink
from trash_agent.core.bus import AsyncioMessageBus
from trash_agent.core.observability import StructuredLogger


class NullLogger:
    """测试日志端口，避免用例依赖标准库日志配置。"""

    def debug(self, message: str, **fields: object) -> None:
        return None

    def info(self, message: str, **fields: object) -> None:
        return None

    def warning(self, message: str, **fields: object) -> None:
        return None

    def error(self, message: str, **fields: object) -> None:
        return None


@pytest.fixture
def logger() -> StructuredLogger:
    return NullLogger()


@pytest.fixture
def metrics() -> InMemoryMetricsSink:
    return InMemoryMetricsSink()


@pytest.fixture
def make_bus(
    logger: StructuredLogger,
    metrics: InMemoryMetricsSink,
) -> Callable[..., AsyncioMessageBus]:
    def factory(
        *,
        queue_size: int = 64,
        handler_timeout_seconds: float = 1.0,
    ) -> AsyncioMessageBus:
        return AsyncioMessageBus(
            logger=logger,
            metrics=metrics,
            queue_size=queue_size,
            handler_timeout_seconds=handler_timeout_seconds,
        )

    return factory
