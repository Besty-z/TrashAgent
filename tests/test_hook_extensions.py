import asyncio
from collections.abc import Callable
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from trash_agent.core.bus import AsyncioMessageBus
from trash_agent.core.domain.enums import HookName, HookStatus, SensorModality
from trash_agent.core.events import (
    ErrorReportedEvent,
    ErrorReportedPayload,
    Event,
    EventType,
    HookCompletedEvent,
    HookRequestedEvent,
    HookRequestedPayload,
    PerceptionNormalizedEvent,
    PerceptionPayload,
    SensorFramePayload,
    SensorFrameReceivedEvent,
)
from trash_agent.core.hooks import HookInput, HookOutput
from trash_agent.extensions.hooks import (
    alarm,
    bag_tear_detection,
    human_presence_wakeup,
    points,
    register_default_hooks,
    tts,
)
from trash_agent.extensions.registry import HookRegistry
from trash_agent.services.hooks import HookService


def _frame_input(data: dict) -> HookInput:
    return HookInput(
        hook_name=HookName.HUMAN_PRESENCE_WAKEUP,
        correlation_id=uuid4(),
        source_event_id=uuid4(),
        data={"event": {"payload": {"data": data}}},
    )


def _perception_input(attributes: dict) -> HookInput:
    return HookInput(
        hook_name=HookName.TTS,
        correlation_id=uuid4(),
        source_event_id=uuid4(),
        data={"event": {"payload": {"attributes": attributes}}},
    )


def _error_input(message: str) -> HookInput:
    return HookInput(
        hook_name=HookName.ALARM,
        correlation_id=uuid4(),
        source_event_id=uuid4(),
        data={
            "event": {
                "payload": {"message": message, "error_type": "RuntimeError"},
            }
        },
    )


def _sensor_frame(modality: SensorModality, data: dict) -> SensorFrameReceivedEvent:
    return SensorFrameReceivedEvent(
        source="test",
        payload=SensorFramePayload(
            sensor_id="s",
            modality=modality,
            sequence=0,
            observed_at=datetime.now(timezone.utc),
            data=data,
        ),
    )


def test_registry_filters_by_condition() -> None:
    registry = HookRegistry()
    register_default_hooks(registry)

    assert registry.matching_hooks(
        _sensor_frame(SensorModality.HUMAN_PRESENCE, {"present": True})
    ) == (HookName.HUMAN_PRESENCE_WAKEUP,)
    assert registry.matching_hooks(
        _sensor_frame(SensorModality.CAMERA, {"tear_score": 0.9})
    ) == (HookName.BAG_TEAR_DETECTION,)
    assert registry.matching_hooks(
        _sensor_frame(SensorModality.GENERIC, {})
    ) == ()


def test_registry_rejects_non_positive_timeout() -> None:
    registry = HookRegistry()

    async def handler(request: HookInput) -> HookOutput:
        return HookOutput(hook_name=request.hook_name, status=HookStatus.SUCCESS)

    with pytest.raises(ValueError, match="timeout_seconds"):
        registry.register(HookName.TTS, handler, timeout_seconds=0)


async def test_hook_service_enforces_per_hook_timeout(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    registry = HookRegistry()
    service = HookService(bus=bus, registry=registry)
    completed: list[HookCompletedEvent] = []

    async def slow_handler(request: HookInput) -> HookOutput:
        await asyncio.sleep(0.5)
        return HookOutput(hook_name=request.hook_name, status=HookStatus.SUCCESS)

    async def completed_handler(event: Event) -> None:
        assert isinstance(event, HookCompletedEvent)
        completed.append(event)

    registry.register(HookName.ALARM, slow_handler, timeout_seconds=0.01)
    bus.subscribe(frozenset({EventType.HOOK_COMPLETED}), completed_handler)
    await bus.start()
    await service.start()
    try:
        await bus.publish(
            HookRequestedEvent(
                source="test",
                payload=HookRequestedPayload(
                    hook_name=HookName.ALARM,
                    input=HookInput(
                        hook_name=HookName.ALARM,
                        correlation_id=uuid4(),
                        source_event_id=uuid4(),
                    ),
                ),
            )
        )
        await bus.join()
        assert completed[0].payload.output.status == HookStatus.FAILED
        assert completed[0].payload.output.reason == "hook_timeout"
    finally:
        await service.stop()
        await bus.stop()


async def test_human_presence_wakeup_detects_presence() -> None:
    output = await human_presence_wakeup(_frame_input({"present": True}))
    assert output.status == HookStatus.SUCCESS
    assert output.data["wakeup"] is True


async def test_human_presence_wakeup_skips_when_absent() -> None:
    output = await human_presence_wakeup(_frame_input({"distance_cm": 200}))
    assert output.status == HookStatus.SKIPPED


async def test_bag_tear_detection_uses_score_threshold() -> None:
    assert (await bag_tear_detection(_frame_input({"tear_score": 0.8}))).data["torn"] is True
    assert (await bag_tear_detection(_frame_input({"tear_score": 0.1}))).data["torn"] is False
    assert (await bag_tear_detection(_frame_input({"torn": True}))).data["torn"] is True


async def test_points_awards_and_skips() -> None:
    awarded = await points(
        _perception_input(
            {"classification": "recyclable", "base_points": 20, "bonus_points": 5}
        )
    )
    assert awarded.status == HookStatus.SUCCESS
    assert awarded.data["points"] == 25

    skipped = await points(_perception_input({"correct_deposit": False}))
    assert skipped.status == HookStatus.SKIPPED


async def test_tts_maps_classification_to_text() -> None:
    output = await tts(_perception_input({"classification": "recyclable"}))
    assert "可回收物" in output.data["text"]


async def test_alarm_reports_error_message() -> None:
    output = await alarm(_error_input("boom"))
    assert output.status == HookStatus.SUCCESS
    assert output.data["level"] == "error"
    assert output.data["message"] == "boom"
