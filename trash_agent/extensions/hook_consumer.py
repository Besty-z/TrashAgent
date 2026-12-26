from ..core.bus import MessageBus, Subscription
from ..core.domain.enums import ActionType, HookName, HookStatus
from ..core.events import (
    ActionRequestedEvent,
    ActionRequestedPayload,
    EventType,
    HookCompletedEvent,
    MetricRecordedEvent,
    MetricRecordedPayload,
)
from ..core.models import ActionCommand
from ._coerce import as_bool, as_float, as_str

_WAKEUP_GREETING = "欢迎使用垃圾分类投放终端，请投放垃圾。"
_DEFAULT_TTS_TEXT = "请正确分类后再投放。"
_DEFAULT_ALARM_MESSAGE = "终端告警。"


class HookActionConsumer:
    """订阅 HookCompletedEvent，把插件结果转换为标准动作或指标，闭环扩展能力。

    钩子处理器保持纯函数，本消费端负责把成功结果映射为决策层标准契约，
    输出设备适配器随后负责执行；消费端不直接操作任何设备。
    """

    name = "hook-action-consumer"

    def __init__(self, *, bus: MessageBus) -> None:
        self._bus = bus
        self._subscription: Subscription | None = None

    async def start(self) -> None:
        if self._subscription is not None:
            return
        self._subscription = self._bus.subscribe(
            frozenset({EventType.HOOK_COMPLETED}),
            self._on_completed,
        )

    async def stop(self) -> None:
        if self._subscription is None:
            return
        self._bus.unsubscribe(self._subscription)
        self._subscription = None

    async def _on_completed(self, event: HookCompletedEvent) -> None:
        output = event.payload.output
        if output.status != HookStatus.SUCCESS:
            return

        if output.hook_name == HookName.HUMAN_PRESENCE_WAKEUP:
            await self._emit_wakeup(event)
        elif output.hook_name == HookName.BAG_TEAR_DETECTION:
            await self._emit_tear_metric(event)
        elif output.hook_name == HookName.POINTS:
            await self._emit_points_metric(event)
        elif output.hook_name == HookName.TTS:
            await self._emit_voice_action(event)
        elif output.hook_name == HookName.ALARM:
            await self._emit_alarm_action(event)

    async def _emit_wakeup(self, event: HookCompletedEvent) -> None:
        await self._publish_action(
            event,
            ActionType.VOICE_PROMPT,
            {"text": _WAKEUP_GREETING},
        )

    async def _emit_voice_action(self, event: HookCompletedEvent) -> None:
        text = as_str(event.payload.output.data.get("text"), _DEFAULT_TTS_TEXT)
        await self._publish_action(event, ActionType.VOICE_PROMPT, {"text": text})

    async def _emit_alarm_action(self, event: HookCompletedEvent) -> None:
        data = event.payload.output.data
        await self._publish_action(
            event,
            ActionType.ALARM,
            {
                "level": as_str(data.get("level"), "error"),
                "message": as_str(data.get("message"), _DEFAULT_ALARM_MESSAGE),
            },
        )

    async def _publish_action(
        self,
        event: HookCompletedEvent,
        action_type: ActionType,
        parameters: dict[str, object],
    ) -> None:
        await self._bus.publish(
            ActionRequestedEvent(
                correlation_id=event.correlation_id,
                source=self.name,
                payload=ActionRequestedPayload(
                    commands=(
                        ActionCommand(
                            action_type=action_type,
                            target_id="terminal",
                            parameters=parameters,
                        ),
                    ),
                ),
            )
        )

    async def _emit_points_metric(self, event: HookCompletedEvent) -> None:
        value = as_float(event.payload.output.data.get("points"), 0.0) or 0.0
        await self._bus.publish(
            MetricRecordedEvent(
                correlation_id=event.correlation_id,
                source=self.name,
                payload=MetricRecordedPayload(
                    name="points.awarded",
                    value=value,
                    tags={"hook": HookName.POINTS.value},
                ),
            )
        )

    async def _emit_tear_metric(self, event: HookCompletedEvent) -> None:
        torn = as_bool(event.payload.output.data.get("torn"))
        await self._bus.publish(
            MetricRecordedEvent(
                correlation_id=event.correlation_id,
                source=self.name,
                payload=MetricRecordedPayload(
                    name="bag.tear_detected",
                    value=1.0 if torn else 0.0,
                    tags={"hook": HookName.BAG_TEAR_DETECTION.value},
                ),
            )
        )
