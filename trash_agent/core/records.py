from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, JsonValue

from .events import Event, EventType


class StoredEvent(BaseModel):
    """持久化事件记录保留完整信封，避免存储模型反向影响消息契约。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID
    event_type: EventType
    correlation_id: UUID
    occurred_at: datetime
    document: dict[str, JsonValue]

    @classmethod
    def from_event(cls, event: Event) -> "StoredEvent":
        return cls(
            event_id=event.event_id,
            event_type=event.event_type,
            correlation_id=event.correlation_id,
            occurred_at=event.occurred_at,
            document=event.model_dump(mode="json"),
        )
