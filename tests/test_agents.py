from collections.abc import Callable
from datetime import datetime, timezone
from uuid import uuid4

from trash_agent.agents.decision import DecisionAgent
from trash_agent.agents.monitor import MonitorAgent
from trash_agent.agents.perception import PerceptionAgent
from trash_agent.core.bus import AsyncioMessageBus
from trash_agent.core.domain.enums import ActionType, RunMode, SensorModality
from trash_agent.core.events import (
    ActionRequestedEvent,
    Event,
    EventType,
    PerceptionNormalizedEvent,
    PerceptionPayload,
    SensorFrameReceivedEvent,
    SensorFramePayload,
    SystemStartedEvent,
    SystemStartedPayload,
)


class RecordingPerceptionAgent(PerceptionAgent):
    def __init__(self, bus: AsyncioMessageBus) -> None:
        super().__init__(bus)
        self.frames: list[SensorFrameReceivedEvent] = []

    async def _on_sensor_frame(self, event: SensorFrameReceivedEvent) -> None:
        self.frames.append(event)


class RecordingMonitorAgent(MonitorAgent):
    def __init__(self, bus: AsyncioMessageBus) -> None:
        super().__init__(bus)
        self.events: list[Event] = []

    async def _observe(self, event: Event) -> None:
        self.events.append(event)


def _sensor_event() -> SensorFrameReceivedEvent:
    return SensorFrameReceivedEvent(
        source="test",
        payload=SensorFramePayload(
            sensor_id="sensor-test",
            modality=SensorModality.GENERIC,
            sequence=1,
            observed_at=datetime.now(timezone.utc),
            data={"signal": 1},
        ),
    )


def _perception_event() -> PerceptionNormalizedEvent:
    return PerceptionNormalizedEvent(
        source="test",
        payload=PerceptionPayload(
            source_event_id=_sensor_event().event_id,
            sensor_id="sensor-test",
            modality=SensorModality.GENERIC,
            observed_at=datetime.now(timezone.utc),
            attributes={"material": "unknown"},
        ),
    )


async def test_perception_agent_receives_sensor_event(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    agent = RecordingPerceptionAgent(bus)
    await bus.start()
    await agent.start()
    try:
        event = _sensor_event()
        await bus.publish(event)
        await bus.join()

        assert agent.frames == [event]
    finally:
        await agent.stop()
        await bus.stop()


def _classified_perception(
    classification: str,
    confidence: float | None = 0.95,
) -> PerceptionNormalizedEvent:
    return PerceptionNormalizedEvent(
        source="test",
        payload=PerceptionPayload(
            source_event_id=uuid4(),
            sensor_id="sensor-test",
            modality=SensorModality.CAMERA,
            observed_at=datetime.now(timezone.utc),
            attributes={"classification": classification},
            confidence=confidence,
        ),
    )


async def _run_decision(
    bus: AsyncioMessageBus,
    agent: DecisionAgent,
    perception: PerceptionNormalizedEvent,
) -> list[ActionRequestedEvent]:
    actions: list[ActionRequestedEvent] = []

    async def action_handler(event: Event) -> None:
        assert isinstance(event, ActionRequestedEvent)
        actions.append(event)

    bus.subscribe(frozenset({EventType.ACTION_REQUESTED}), action_handler)
    await bus.start()
    await agent.start()
    try:
        await bus.publish(perception)
        await bus.join()
    finally:
        await agent.stop()
        await bus.stop()
    return actions


async def test_decision_ignores_perception_without_classification(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    agent = DecisionAgent(bus)
    assert await _run_decision(bus, agent, _perception_event()) == []


async def test_decision_opens_door_and_records_for_classified(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    agent = DecisionAgent(bus)
    actions = await _run_decision(
        bus,
        agent,
        _classified_perception("recyclable", confidence=0.95),
    )

    assert len(actions) == 1
    commands = actions[0].payload.commands
    assert {c.action_type for c in commands} == {ActionType.OPEN_DOOR, ActionType.RECORD}
    door = next(c for c in commands if c.action_type == ActionType.OPEN_DOOR)
    assert door.parameters["bin"] == "recyclable"


async def test_decision_emits_guidance_for_low_confidence(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    agent = DecisionAgent(bus)
    actions = await _run_decision(
        bus,
        agent,
        _classified_perception("recyclable", confidence=0.3),
    )

    commands = actions[0].payload.commands
    assert {c.action_type for c in commands} == {ActionType.VOICE_PROMPT}


async def test_decision_emits_alarm_for_unknown_classification(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    agent = DecisionAgent(bus)
    actions = await _run_decision(bus, agent, _classified_perception("gold"))

    commands = actions[0].payload.commands
    assert {c.action_type for c in commands} == {ActionType.VOICE_PROMPT, ActionType.ALARM}


async def test_perception_agent_normalizes_sensor_frame(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    agent = PerceptionAgent(bus)
    perceptions: list[PerceptionNormalizedEvent] = []

    async def handler(event: Event) -> None:
        assert isinstance(event, PerceptionNormalizedEvent)
        perceptions.append(event)

    bus.subscribe(frozenset({EventType.PERCEPTION_NORMALIZED}), handler)
    await bus.start()
    await agent.start()
    try:
        event = SensorFrameReceivedEvent(
            source="test",
            payload=SensorFramePayload(
                sensor_id="sensor-test",
                modality=SensorModality.CAMERA,
                sequence=1,
                observed_at=datetime.now(timezone.utc),
                data={"classification": "recyclable", "confidence": 0.9},
            ),
        )
        await bus.publish(event)
        await bus.join()

        assert len(perceptions) == 1
        payload = perceptions[0].payload
        assert payload.source_event_id == event.event_id
        assert payload.modality == SensorModality.CAMERA
        assert payload.attributes["classification"] == "recyclable"
        assert payload.confidence == 0.9
    finally:
        await agent.stop()
        await bus.stop()


async def test_monitor_agent_observes_all_events(
    make_bus: Callable[..., AsyncioMessageBus],
) -> None:
    bus = make_bus()
    agent = RecordingMonitorAgent(bus)
    await bus.start()
    await agent.start()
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

        assert agent.events == [event]
    finally:
        await agent.stop()
        await bus.stop()
