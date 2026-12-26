import asyncio
import traceback
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Protocol, TypeAlias

from .events import ErrorReportedEvent, ErrorReportedPayload, Event, EventType
from .observability import MetricsSink, StructuredLogger

EventHandler: TypeAlias = Callable[[Event], Awaitable[None]]


class MessageBusQueueFull(RuntimeError):
    """总线处理器内部发布衍生事件时，队列已满且不能等待自身排空。"""


@dataclass(frozen=True)
class Subscription:
    """订阅令牌只用于取消注册，不暴露订阅者身份。"""

    token: int
    handler: EventHandler
    event_types: frozenset[EventType] | None


class MessageBus(Protocol):
    """模块间唯一通信端口，禁止业务模块持有彼此的具体引用。"""

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def publish(self, event: Event) -> None: ...

    def subscribe(
        self,
        event_types: Iterable[EventType] | None,
        handler: EventHandler,
    ) -> Subscription: ...

    def unsubscribe(self, subscription: Subscription) -> None: ...

    async def join(self) -> None: ...


class AsyncioMessageBus:
    """进程内有界异步总线。

    使用串行分发保证同一订阅者的事件顺序；处理器超时和异常会被转换为
    ErrorReportedEvent，避免单个模块拖垮整个终端流程。
    """

    def __init__(
        self,
        *,
        logger: StructuredLogger,
        metrics: MetricsSink,
        queue_size: int = 1024,
        handler_timeout_seconds: float = 5.0,
    ) -> None:
        if queue_size <= 0:
            raise ValueError("queue_size 必须大于 0")
        if handler_timeout_seconds <= 0:
            raise ValueError("handler_timeout_seconds 必须大于 0")

        self._logger = logger
        self._metrics = metrics
        self._handler_timeout_seconds = handler_timeout_seconds
        self._queue: asyncio.Queue[Event | None] = asyncio.Queue(maxsize=queue_size)
        self._subscriptions: dict[int, Subscription] = {}
        self._next_token = 0
        self._worker: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._worker is not None and not self._worker.done()

    async def start(self) -> None:
        if self.running:
            return
        self._worker = asyncio.create_task(
            self._run(),
            name="trash-agent-message-bus",
        )

    async def stop(self) -> None:
        worker = self._worker
        if worker is None:
            return
        if worker is asyncio.current_task():
            raise RuntimeError("消息总线不能在自身处理器内停止")

        # 停止标记位于队列尾部，确保已入队事件先完成分发。
        await self._queue.put(None)
        try:
            await worker
        finally:
            self._worker = None

    async def publish(self, event: Event) -> None:
        if not self.running:
            raise RuntimeError("消息总线尚未启动")

        if asyncio.current_task() is self._worker:
            try:
                self._queue.put_nowait(event)
            except asyncio.QueueFull as exc:
                self._metrics.increment(
                    "events.publish_rejected",
                    tags={"event_type": event.event_type.value},
                )
                raise MessageBusQueueFull("消息总线队列已满") from exc
        else:
            await self._queue.put(event)

        self._logger.info(
            "event.published",
            event=event.model_dump(mode="json"),
        )
        self._metrics.increment(
            "events.published",
            tags={"event_type": event.event_type.value},
        )

    def subscribe(
        self,
        event_types: Iterable[EventType] | None,
        handler: EventHandler,
    ) -> Subscription:
        normalized = None if event_types is None else frozenset(event_types)
        token = self._next_token
        self._next_token += 1
        subscription = Subscription(
            token=token,
            handler=handler,
            event_types=normalized,
        )
        self._subscriptions[token] = subscription
        return subscription

    def unsubscribe(self, subscription: Subscription) -> None:
        self._subscriptions.pop(subscription.token, None)

    async def join(self) -> None:
        """等待当前已入队事件及其衍生事件全部分发完成。"""

        await self._queue.join()

    async def _run(self) -> None:
        while True:
            event = await self._queue.get()
            try:
                if event is None:
                    return
                await self._dispatch(event)
            finally:
                self._queue.task_done()

    async def _dispatch(self, event: Event) -> None:
        subscriptions = tuple(self._subscriptions.values())
        for subscription in subscriptions:
            if (
                subscription.event_types is not None
                and event.event_type not in subscription.event_types
            ):
                continue

            try:
                await asyncio.wait_for(
                    subscription.handler(event),
                    timeout=self._handler_timeout_seconds,
                )
            except TimeoutError:
                await self._report_handler_error(
                    event=event,
                    component="message-bus",
                    error=TimeoutError("事件处理器执行超时"),
                )
            except Exception as exc:
                await self._report_handler_error(
                    event=event,
                    component="message-bus",
                    error=exc,
                )

    async def _report_handler_error(self, *, event: Event, component: str, error: Exception) -> None:
        error_event = ErrorReportedEvent(
            correlation_id=event.correlation_id,
            source=component,
            payload=ErrorReportedPayload(
                component=component,
                error_type=type(error).__name__,
                message=str(error) or type(error).__name__,
                original_event_id=event.event_id,
                context={"traceback": traceback.format_exc()},
            ),
        )

        # 处理器仍在总线工作线程中，使用非阻塞入队避免队列满时自锁。
        try:
            self._queue.put_nowait(error_event)
        except asyncio.QueueFull:
            self._metrics.increment("events.error_queue_full")
            self._logger.error(
                "event.error_queue_full",
                event=error_event.model_dump(mode="json"),
            )
