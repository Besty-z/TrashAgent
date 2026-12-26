from collections.abc import Awaitable, Callable
from typing import Protocol, TypeAlias
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from .domain.enums import HookName, HookStatus


class HookInput(BaseModel):
    """固定钩子入参，业务数据放在 data 中但保留统一追踪上下文。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    hook_name: HookName
    correlation_id: UUID
    source_event_id: UUID
    data: dict[str, JsonValue] = Field(default_factory=dict)


class HookOutput(BaseModel):
    """固定钩子出参，失败不能直接改写核心流程状态。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    hook_name: HookName
    status: HookStatus
    reason: str | None = Field(default=None, max_length=500)
    data: dict[str, JsonValue] = Field(default_factory=dict)


class Hook(Protocol):
    """钩子协议只定义异步输入输出，不约束插件内部实现。"""

    async def __call__(self, request: HookInput) -> HookOutput: ...


HookHandler: TypeAlias = Callable[[HookInput], Awaitable[HookOutput]]
