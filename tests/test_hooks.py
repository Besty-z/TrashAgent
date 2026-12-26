from collections.abc import Callable
from uuid import uuid4

import pytest

from trash_agent.core.bus import AsyncioMessageBus
from trash_agent.core.domain.enums import HookName, HookStatus, RunMode
from trash_agent.core.events import (
    Event,
    EventType,
    HookCompletedEvent,
    HookRequestedEvent,
    HookRequestedPayload,
    SystemStartedEvent,
    SystemStartedPayload,
)
from trash_agent.core.hooks import HookInput, HookOutput
from trash_agent.extensions.registry import HookRegistry
from trash_agent.services.hooks import HookService


def _request_event(hook_name: HookName) -> HookRequestedEvent:
    return HookRequestedEvent(
        source="test",
        payload=HookRequestedPayload(
            hook_name=hook_name,
            input=HookInput(
                hook_name=hook_name,
                correlation_id=uuid4(),
                source_event_id=uuid4(),
                data={"text": "hello"},
            ),
        ),
    )


def test_registry_rejects_duplicate_hook() -> None:
    registry = HookRegistry()

    async def handler(request: HookInput) -> HookOutput:
        return HookOutput(hook_name=request.hook_name, status=HookStatus.SUCCESS)

    registry.register(HookName.TTS, handler)
    with pytest.raises(ValueError, match="已注册"):
        registry.register(HookName.TTS, handler)


async def test_hook_service_dispatches_by_event(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    registry = HookRegistry()
    service = HookService(bus=bus, registry=registry)
    received: list[HookInput] = []
    completed: list[HookCompletedEvent] = []

    async def handler(request: HookInput) -> HookOutput:
        received.append(request)
        return HookOutput(
            hook_name=request.hook_name,
            status=HookStatus.SUCCESS,
            data={"played": True},
        )

    async def completed_handler(event: Event) -> None:
        assert isinstance(event, HookCompletedEvent)
        completed.append(event)

    registry.register(HookName.TTS, handler)
    bus.subscribe(frozenset({EventType.HOOK_COMPLETED}), completed_handler)
    await bus.start()
    await service.start()
    try:
        request_event = _request_event(HookName.TTS)
        await bus.publish(request_event)
        await bus.join()

        assert received == [request_event.payload.input]
        assert len(completed) == 1
        assert completed[0].payload.output.status == HookStatus.SUCCESS
        assert completed[0].payload.request_event_id == request_event.event_id
    finally:
        await service.stop()
        await bus.stop()


async def test_hook_service_marks_missing_hook_as_skipped(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    service = HookService(bus=bus, registry=HookRegistry())
    completed: list[HookCompletedEvent] = []

    async def completed_handler(event: Event) -> None:
        assert isinstance(event, HookCompletedEvent)
        completed.append(event)

    bus.subscribe(frozenset({EventType.HOOK_COMPLETED}), completed_handler)
    await bus.start()
    await service.start()
    try:
        await bus.publish(_request_event(HookName.POINTS))
        await bus.join()

        assert completed[0].payload.output.status == HookStatus.SKIPPED
    finally:
        await service.stop()
        await bus.stop()


async def test_hook_service_contains_plugin_failure(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    registry = HookRegistry()
    service = HookService(bus=bus, registry=registry)
    completed: list[HookCompletedEvent] = []

    async def broken_handler(request: HookInput) -> HookOutput:
        raise RuntimeError("plugin failed")

    async def completed_handler(event: Event) -> None:
        assert isinstance(event, HookCompletedEvent)
        completed.append(event)

    registry.register(HookName.ALARM, broken_handler)
    bus.subscribe(frozenset({EventType.HOOK_COMPLETED}), completed_handler)
    await bus.start()
    await service.start()
    try:
        await bus.publish(_request_event(HookName.ALARM))
        await bus.join()

        assert completed[0].payload.output.status == HookStatus.FAILED
        assert "plugin failed" in (completed[0].payload.output.reason or "")
    finally:
        await service.stop()
        await bus.stop()


async def test_hook_can_be_bound_to_event_without_core_changes(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    registry = HookRegistry()
    service = HookService(bus=bus, registry=registry)
    received: list[HookInput] = []

    async def handler(request: HookInput) -> HookOutput:
        received.append(request)
        return HookOutput(hook_name=request.hook_name, status=HookStatus.SUCCESS)

    registry.register(
        HookName.TTS,
        handler,
        trigger_events=frozenset({EventType.SYSTEM_STARTED}),
    )
    await bus.start()
    await service.start()
    try:
        event = SystemStartedEvent(
            source="test",
            payload=SystemStartedPayload(
                terminal_id="terminal-test",
                run_mode=RunMode.SIMULATION,
            ),
        )
        await bus.publish(event)
        await bus.join()

        assert len(received) == 1
        assert received[0].source_event_id == event.event_id
        assert received[0].correlation_id == event.correlation_id
    finally:
        await service.stop()
        await bus.stop()
