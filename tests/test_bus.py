import asyncio
from collections.abc import Callable

import pytest

from trash_agent.adapters.observability.metrics import InMemoryMetricsSink
from trash_agent.core.bus import AsyncioMessageBus
from trash_agent.core.domain.enums import RunMode
from trash_agent.core.events import (
    ErrorReportedEvent,
    Event,
    EventType,
    MetricRecordedEvent,
    MetricRecordedPayload,
    SystemStartedEvent,
    SystemStartedPayload,
)


def _event() -> SystemStartedEvent:
    return SystemStartedEvent(
        source="test",
        payload=SystemStartedPayload(terminal_id="terminal-test", run_mode=RunMode.SIMULATION),
    )


async def test_bus_routes_only_matching_events(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    received: list[Event] = []

    async def handler(event: Event) -> None:
        received.append(event)

    bus.subscribe(frozenset({EventType.SYSTEM_STARTED}), handler)
    bus.subscribe(frozenset({EventType.ACTION_REQUESTED}), handler)
    await bus.start()
    try:
        event = _event()
        await bus.publish(event)
        await bus.join()

        assert received == [event]
    finally:
        await bus.stop()


async def test_bus_converts_handler_exception_to_error_event(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    errors: list[ErrorReportedEvent] = []

    async def broken_handler(event: Event) -> None:
        raise RuntimeError("boom")

    async def error_handler(event: Event) -> None:
        assert isinstance(event, ErrorReportedEvent)
        errors.append(event)

    bus.subscribe(frozenset({EventType.SYSTEM_STARTED}), broken_handler)
    bus.subscribe(frozenset({EventType.ERROR_REPORTED}), error_handler)
    await bus.start()
    try:
        event = _event()
        await bus.publish(event)
        await bus.join()

        assert len(errors) == 1
        assert errors[0].payload.error_type == "RuntimeError"
        assert errors[0].payload.original_event_id == event.event_id
        assert errors[0].correlation_id == event.correlation_id
    finally:
        await bus.stop()


async def test_bus_reports_handler_timeout(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus(handler_timeout_seconds=0.01)
    errors: list[ErrorReportedEvent] = []

    async def slow_handler(event: Event) -> None:
        await asyncio.sleep(0.05)

    async def error_handler(event: Event) -> None:
        assert isinstance(event, ErrorReportedEvent)
        errors.append(event)

    bus.subscribe(frozenset({EventType.SYSTEM_STARTED}), slow_handler)
    bus.subscribe(frozenset({EventType.ERROR_REPORTED}), error_handler)
    await bus.start()
    try:
        await bus.publish(_event())
        await bus.join()

        assert len(errors) == 1
        assert errors[0].payload.error_type == "TimeoutError"
    finally:
        await bus.stop()


async def test_bus_unsubscribe_stops_delivery(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    received: list[Event] = []

    async def handler(event: Event) -> None:
        received.append(event)

    subscription = bus.subscribe(None, handler)
    bus.unsubscribe(subscription)
    await bus.start()
    try:
        await bus.publish(_event())
        await bus.join()

        assert received == []
    finally:
        await bus.stop()


async def test_bus_rejects_publish_before_start(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()

    with pytest.raises(RuntimeError, match="尚未启动"):
        await bus.publish(_event())


async def test_bus_records_publish_metrics(
    make_bus: Callable[..., AsyncioMessageBus],
    metrics: InMemoryMetricsSink,
) -> None:
    bus = make_bus()
    await bus.start()
    try:
        await bus.publish(_event())
        await bus.join()

        key = "events.published{event_type=system.started}"
        assert metrics.snapshot()[key] == 1
    finally:
        await bus.stop()


async def test_internal_publish_overload_does_not_deadlock(
    make_bus: Callable[..., AsyncioMessageBus],
    metrics: InMemoryMetricsSink,
) -> None:
    bus = make_bus(queue_size=1)
    derived: list[MetricRecordedEvent] = []

    async def producer(event: Event) -> None:
        for _ in range(3):
            await bus.publish(
                MetricRecordedEvent(
                    source="test",
                    payload=MetricRecordedPayload(name="test.counter", value=1),
                )
            )

    async def collector(event: Event) -> None:
        assert isinstance(event, MetricRecordedEvent)
        derived.append(event)

    bus.subscribe(frozenset({EventType.SYSTEM_STARTED}), producer)
    bus.subscribe(frozenset({EventType.METRIC_RECORDED}), collector)
    await bus.start()
    try:
        await asyncio.wait_for(bus.publish(_event()), timeout=0.5)
        await asyncio.wait_for(bus.join(), timeout=0.5)

        assert len(derived) == 1
        assert metrics.snapshot()[
            "events.publish_rejected{event_type=metric.recorded}"
        ] == 1
        assert metrics.snapshot()["events.error_queue_full"] == 1
        assert bus.running
    finally:
        await bus.stop()
