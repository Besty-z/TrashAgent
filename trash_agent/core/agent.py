from abc import ABC, abstractmethod
from typing import ClassVar

from .bus import MessageBus, Subscription
from .events import Event, EventType


class Agent(ABC):
    """Agent 只通过总线收发事件，生命周期与业务处理分离。"""

    name: ClassVar[str]
    subscribed_events: ClassVar[frozenset[EventType] | None]

    def __init__(self, bus: MessageBus) -> None:
        self._bus = bus
        self._subscription: Subscription | None = None

    @property
    def running(self) -> bool:
        return self._subscription is not None

    async def start(self) -> None:
        if self._subscription is not None:
            return
        self._subscription = self._bus.subscribe(
            self.subscribed_events,
            self._receive,
        )

    async def stop(self) -> None:
        if self._subscription is None:
            return
        self._bus.unsubscribe(self._subscription)
        self._subscription = None

    async def _receive(self, event: Event) -> None:
        # 异常边界集中在总线，避免每个 Agent 重复实现错误上报。
        await self.handle_event(event)

    @abstractmethod
    async def handle_event(self, event: Event) -> None:
        """只处理已订阅事件；具体业务规则在后续迭代注入。"""
