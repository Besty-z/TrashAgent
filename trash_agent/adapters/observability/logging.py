import json
import logging
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any


class JsonLogFormatter(logging.Formatter):
    """将标准库日志转换为可采集的单行 JSON，避免额外日志依赖。"""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        fields = getattr(record, "structured_fields", None)
        if isinstance(fields, Mapping):
            payload.update(fields)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


class StandardStructuredLogger:
    """标准库日志适配器，统一字段入口但不改变 core 的端口契约。"""

    def __init__(self, logger: logging.Logger) -> None:
        self._logger = logger

    def _write(self, level: int, message: str, fields: Mapping[str, object]) -> None:
        self._logger.log(
            level,
            message,
            extra={"structured_fields": dict(fields)},
        )

    def debug(self, message: str, **fields: object) -> None:
        self._write(logging.DEBUG, message, fields)

    def info(self, message: str, **fields: object) -> None:
        self._write(logging.INFO, message, fields)

    def warning(self, message: str, **fields: object) -> None:
        self._write(logging.WARNING, message, fields)

    def error(self, message: str, **fields: object) -> None:
        self._write(logging.ERROR, message, fields)


def configure_logging(level: str) -> None:
    """入口统一配置 JSON 日志，防止默认处理器输出两套格式。"""

    root = logging.getLogger()
    root.setLevel(level)
    for handler in root.handlers[:]:
        root.removeHandler(handler)
        handler.close()

    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    root.addHandler(handler)
