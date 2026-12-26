from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..core.domain.enums import RunMode


class Settings(BaseSettings):
    """所有环境差异集中在配置边界，业务模块只读取标准化字段。"""

    model_config = SettingsConfigDict(
        env_prefix="TRASH_AGENT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    terminal_id: str = Field(default="terminal-01", min_length=1, max_length=128)
    run_mode: RunMode = RunMode.SIMULATION
    sensor_source: str = Field(default="generic", min_length=1, max_length=64)
    model_base_url: str | None = None
    model_name: str | None = None
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    sqlite_path: Path = Path("data/trash_agent.db")
    bus_queue_size: int = Field(default=1024, ge=1, le=100_000)
    handler_timeout_seconds: float = Field(default=5.0, gt=0, le=300)
    hook_timeout_seconds: float | None = Field(default=3.0, gt=0, le=300)

    @field_validator("model_base_url", "model_name", "hook_timeout_seconds", mode="before")
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value
