from collections.abc import Mapping
from typing import Protocol


class StructuredLogger(Protocol):
    """统一结构化日志端口，core 不依赖具体日志后端。"""

    def debug(self, message: str, **fields: object) -> None: ...

    def info(self, message: str, **fields: object) -> None: ...

    def warning(self, message: str, **fields: object) -> None: ...

    def error(self, message: str, **fields: object) -> None: ...


class MetricsSink(Protocol):
    """统一指标端口，后续可替换为本地、终端或远端指标实现。"""

    def increment(
        self,
        name: str,
        *,
        value: int = 1,
        tags: Mapping[str, str] | None = None,
    ) -> None: ...

    def gauge(
        self,
        name: str,
        value: float,
        *,
        tags: Mapping[str, str] | None = None,
    ) -> None: ...
