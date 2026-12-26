from ..core.bus import MessageBus, Subscription
from ..core.events import Event
from ..core.observability import MetricsSink, StructuredLogger
from ..core.ports.repositories import EventRepository
from ..core.records import StoredEvent


class EventStoreService:
    """事件持久化投影，通过仓储端口隔离 SQLite 与后续数据库实现。"""

    name = "event-store"

    def __init__(
        self,
        *,
        bus: MessageBus,
        repository: EventRepository,
        logger: StructuredLogger,
        metrics: MetricsSink,
    ) -> None:
        self._bus = bus
        self._repository = repository
        self._logger = logger
        self._metrics = metrics
        self._subscription: Subscription | None = None

    async def start(self) -> None:
        if self._subscription is not None:
            return
        self._subscription = self._bus.subscribe(None, self._on_event)

    async def stop(self) -> None:
        if self._subscription is None:
            return
        self._bus.unsubscribe(self._subscription)
        self._subscription = None

    async def _on_event(self, event: Event) -> None:
        try:
            await self._repository.add(StoredEvent.from_event(event))
        except Exception as exc:
            # 存储故障不再发布 ErrorReportedEvent，避免投影失败形成递归错误风暴。
            self._metrics.increment("event_store.failures")
            self._logger.error(
                "event_store.failed",
                event_id=str(event.event_id),
                event_type=event.event_type.value,
                error_type=type(exc).__name__,
                error=str(exc),
            )
