from abc import ABC, abstractmethod
from typing import ClassVar

from ...core.bus import MessageBus, Subscription
from ...core.domain.enums import ActionType
from ...core.events import (
    ActionCompletedEvent,
    ActionCompletedPayload,
    ActionRequestedEvent,
    ErrorReportedEvent,
    ErrorReportedPayload,
    EventType,
)
from ...core.models import ActionCommand
from ...core.observability import StructuredLogger


class OutputDeviceAdapter(ABC):
    """输出设备只消费动作事件，执行结果也通过事件返回。"""

    name: ClassVar[str] = "output-device"

    def __init__(
        self,
        *,
        bus: MessageBus,
        logger: StructuredLogger,
        device_id: str,
    ) -> None:
        self._bus = bus
        self._logger = logger
        self._device_id = device_id
        self._subscription: Subscription | None = None

    @property
    def device_id(self) -> str:
        return self._device_id

    @property
    @abstractmethod
    def supported_actions(self) -> frozenset[ActionType]:
        """声明能力边界，避免把不相关动作发给具体设备。"""

    @abstractmethod
    async def execute(self, command: ActionCommand) -> None:
        """将标准动作转换为设备协议；实现必须给出明确完成或异常。"""

    async def start(self) -> None:
        if self._subscription is not None:
            return
        self._subscription = self._bus.subscribe(
            frozenset({EventType.ACTION_REQUESTED}),
            self._on_action_requested,
        )

    async def stop(self) -> None:
        if self._subscription is None:
            return
        self._bus.unsubscribe(self._subscription)
        self._subscription = None

    async def _on_action_requested(self, event: ActionRequestedEvent) -> None:
        for command in event.payload.commands:
            if (
                command.target_id != self.device_id
                or command.action_type not in self.supported_actions
            ):
                continue

            try:
                await self.execute(command)
            except Exception as exc:
                await self._publish_failure(event, command, exc)
            else:
                await self._bus.publish(
                    ActionCompletedEvent(
                        correlation_id=event.correlation_id,
                        source=f"output:{self.device_id}",
                        payload=ActionCompletedPayload(
                            command_id=command.command_id,
                            action_type=command.action_type,
                            success=True,
                        ),
                    )
                )

    async def _publish_failure(
        self,
        event: ActionRequestedEvent,
        command: ActionCommand,
        error: Exception,
    ) -> None:
        detail = str(error) or type(error).__name__
        await self._bus.publish(
            ActionCompletedEvent(
                correlation_id=event.correlation_id,
                source=f"output:{self.device_id}",
                payload=ActionCompletedPayload(
                    command_id=command.command_id,
                    action_type=command.action_type,
                    success=False,
                    detail=detail[:500],
                ),
            )
        )
        await self._bus.publish(
            ErrorReportedEvent(
                correlation_id=event.correlation_id,
                source=f"output:{self.device_id}",
                payload=ErrorReportedPayload(
                    component=self.name,
                    error_type=type(error).__name__,
                    message=detail[:1000],
                    original_event_id=event.event_id,
                    context={
                        "command_id": str(command.command_id),
                        "action_type": command.action_type.value,
                    },
                ),
            )
        )
