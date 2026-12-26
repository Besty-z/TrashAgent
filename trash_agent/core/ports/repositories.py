from typing import Generic, Protocol, TypeVar
from uuid import UUID

from ..records import StoredEvent

T = TypeVar("T")


class Repository(Generic[T], Protocol):
    """通用仓储端口，业务层不感知 SQLite、MySQL 或驱动实现。"""

    async def add(self, item: T) -> T: ...

    async def get(self, item_id: UUID) -> T | None: ...


class EventRepository(Repository[StoredEvent], Protocol):
    """事件仓储额外提供按投放链路回溯能力。"""

    async def list_by_correlation(
        self,
        correlation_id: UUID,
        *,
        limit: int = 100,
    ) -> list[StoredEvent]: ...
