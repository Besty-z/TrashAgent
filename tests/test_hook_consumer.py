from collections.abc import Callable
from datetime import datetime, timezone
from uuid import uuid4

from trash_agent.core.bus import AsyncioMessageBus
from trash_agent.core.domain.enums import ActionType, HookName, HookStatus, SensorModality
from trash_agent.core.events import (
    ActionRequestedEvent,
    Event,
    EventType,
    HookCompletedEvent,
    HookCompletedPayload,
    MetricRecordedEvent,
    SensorFramePayload,
    SensorFrameReceivedEvent,
)
from trash_agent.core.hooks import HookOutput
from trash_agent.core.observability import StructuredLogger
from trash_agent.extensions.hook_consumer import HookActionConsumer
from trash_agent.extensions.hooks import register_default_hooks
from trash_agent.extensions.registry import HookRegistry
from trash_agent.services.hooks import HookService


def _completed(
    hook_name: HookName,
    status: HookStatus,
    data: dict,
) -> HookCompletedEvent:
    return HookCompletedEvent(
        source="test",
        payload=HookCompletedPayload(
            request_event_id=uuid4(),
            output=HookOutput(hook_name=hook_name, status=status, data=data),
        ),
    )


async def test_consumer_emits_voice_action_for_tts(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    consumer = HookActionConsumer(bus=bus)
    actions: list[ActionRequestedEvent] = []

    async def capture(event: Event) -> None:
        assert isinstance(event, ActionRequestedEvent)
        actions.append(event)

    bus.subscribe(frozenset({EventType.ACTION_REQUESTED}), capture)
    await bus.start()
    await consumer.start()
    try:
        await bus.publish(
            _completed(HookName.TTS, HookStatus.SUCCESS, {"text": "请投入可回收物"})
        )
        await bus.join()

        assert len(actions) == 1
        command = actions[0].payload.commands[0]
        assert command.action_type == ActionType.VOICE_PROMPT
        assert command.parameters["text"] == "请投入可回收物"
    finally:
        await consumer.stop()
        await bus.stop()


async def test_consumer_emits_alarm_action(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    consumer = HookActionConsumer(bus=bus)
    actions: list[ActionRequestedEvent] = []

    async def capture(event: Event) -> None:
        assert isinstance(event, ActionRequestedEvent)
        actions.append(event)

    bus.subscribe(frozenset({EventType.ACTION_REQUESTED}), capture)
    await bus.start()
    await consumer.start()
    try:
        await bus.publish(
            _completed(
                HookName.ALARM,
                HookStatus.SUCCESS,
                {"level": "error", "message": "破袋告警"},
            )
        )
        await bus.join()

        assert len(actions) == 1
        command = actions[0].payload.commands[0]
        assert command.action_type == ActionType.ALARM
        assert command.parameters["message"] == "破袋告警"
    finally:
        await consumer.stop()
        await bus.stop()


async def test_consumer_emits_points_metric(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    consumer = HookActionConsumer(bus=bus)
    metrics: list[MetricRecordedEvent] = []

    async def capture(event: Event) -> None:
        assert isinstance(event, MetricRecordedEvent)
        metrics.append(event)

    bus.subscribe(frozenset({EventType.METRIC_RECORDED}), capture)
    await bus.start()
    await consumer.start()
    try:
        await bus.publish(_completed(HookName.POINTS, HookStatus.SUCCESS, {"points": 25}))
        await bus.join()

        assert metrics[0].payload.name == "points.awarded"
        assert metrics[0].payload.value == 25.0
    finally:
        await consumer.stop()
        await bus.stop()


async def test_consumer_ignores_skipped_or_failed(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    consumer = HookActionConsumer(bus=bus)
    seen: list[Event] = []

    async def capture(event: Event) -> None:
        seen.append(event)

    bus.subscribe(
        frozenset({EventType.ACTION_REQUESTED, EventType.METRIC_RECORDED}),
        capture,
    )
    await bus.start()
    await consumer.start()
    try:
        await bus.publish(_completed(HookName.TTS, HookStatus.SKIPPED, {}))
        await bus.publish(_completed(HookName.ALARM, HookStatus.FAILED, {}))
        await bus.join()

        assert seen == []
    finally:
        await consumer.stop()
        await bus.stop()


async def test_human_presence_frame_triggers_wakeup_action(
    make_bus: Callable[..., AsyncioMessageBus],
    logger: StructuredLogger,
) -> None:
    bus = make_bus()
    registry = HookRegistry()
    register_default_hooks(registry)
    service = HookService(bus=bus, registry=registry)
    consumer = HookActionConsumer(bus=bus)
    actions: list[ActionRequestedEvent] = []

    async def capture(event: Event) -> None:
        assert isinstance(event, ActionRequestedEvent)
        actions.append(event)

    bus.subscribe(frozenset({EventType.ACTION_REQUESTED}), capture)
    await bus.start()
    await service.start()
    await consumer.start()
    try:
        await bus.publish(
            SensorFrameReceivedEvent(
                source="test",
                payload=SensorFramePayload(
                    sensor_id="s",
                    modality=SensorModality.HUMAN_PRESENCE,
                    sequence=0,
                    observed_at=datetime.now(timezone.utc),
                    data={"present": True},
                ),
            )
        )
        await bus.join()

        assert len(actions) == 1
        assert actions[0].payload.commands[0].action_type == ActionType.VOICE_PROMPT
    finally:
        await consumer.stop()
        await service.stop()
        await bus.stop()
