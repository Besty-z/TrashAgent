from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from .domain.enums import ActionType


class ActionCommand(BaseModel):
    """标准动作指令是决策 Agent 与输出设备之间的唯一契约。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    command_id: UUID = Field(default_factory=uuid4)
    action_type: ActionType
    target_id: str = Field(default="terminal", min_length=1, max_length=128)
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    reason: str | None = Field(default=None, max_length=500)
