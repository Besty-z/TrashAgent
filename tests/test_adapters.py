from collections.abc import Callable, Mapping

from pydantic import JsonValue

from trash_agent.adapters.observability.metrics import InMemoryMetricsSink
from trash_agent.adapters.outputs.base import OutputDeviceAdapter
from trash_agent.adapters.outputs.simulated import SimulatedOutputDeviceAdapter
from trash_agent.adapters.sensors.simulated import SimulatedSensorAdapter
from trash_agent.core.bus import AsyncioMessageBus
from trash_agent.core.domain.enums import ActionType, SensorModality
from trash_agent.core.events import (
    ActionCompletedEvent,
    ActionRequestedEvent,
    ActionRequestedPayload,
    Event,
    EventType,
    SensorFrameReceivedEvent,
)
from trash_agent.core.models import ActionCommand
from trash_agent.core.observability import StructuredLogger


class RecordingOutputAdapter(OutputDeviceAdapter):
    name = "recording-output"

    def __init__(
        self,
        *,
        bus: AsyncioMessageBus,
        logger: StructuredLogger,
        device_id: str,
    ) -> None:
        super().__init__(bus=bus, logger=logger, device_id=device_id)
        self.commands: list[ActionCommand] = []

    @property
    def supported_actions(self) -> frozenset[ActionType]:
        return frozenset({ActionType.OPEN_DOOR})

    async def execute(self, command: ActionCommand) -> None:
        self.commands.append(command)


async def test_simulated_sensor_publishes_unified_event(
    make_bus: Callable[..., AsyncioMessageBus],
    logger: StructuredLogger,
    metrics: InMemoryMetricsSink,
) -> None:
    bus = make_bus()
    adapter = SimulatedSensorAdapter(
        bus=bus,
        logger=logger,
        sensor_id="terminal-test",
    )
    received: list[SensorFrameReceivedEvent] = []

    async def handler(event: Event) -> None:
        assert isinstance(event, SensorFrameReceivedEvent)
        received.append(event)

    bus.subscribe(frozenset({EventType.SENSOR_FRAME_RECEIVED}), handler)
    await bus.start()
    await adapter.start()
    try:
        data: Mapping[str, JsonValue] = {"signal": 1}
        await adapter.emit_sample(modality=SensorModality.GENERIC, data=data)
        await bus.join()

        assert len(received) == 1
        assert received[0].payload.sensor_id == "terminal-test"
        assert received[0].payload.data == {"signal": 1}
        assert metrics.snapshot()["events.published{event_type=sensor.frame_received}"] == 1
    finally:
        await adapter.stop()
        await bus.stop()


async def test_output_adapter_consumes_action_event(
    make_bus: Callable[..., AsyncioMessageBus],
    logger: StructuredLogger,
) -> None:
    bus = make_bus()
    adapter = RecordingOutputAdapter(
        bus=bus,
        logger=logger,
        device_id="terminal-test",
    )
    completed: list[ActionCompletedEvent] = []

    async def handler(event: Event) -> None:
        assert isinstance(event, ActionCompletedEvent)
        completed.append(event)

    bus.subscribe(frozenset({EventType.ACTION_COMPLETED}), handler)
    await bus.start()
    await adapter.start()
    try:
        command = ActionCommand(action_type=ActionType.OPEN_DOOR, target_id="terminal-test")
        await bus.publish(
            ActionRequestedEvent(
                source="test",
                payload=ActionRequestedPayload(commands=(command,)),
            )
        )
        await bus.join()

        assert adapter.commands == [command]
        assert len(completed) == 1
        assert completed[0].payload.command_id == command.command_id
        assert completed[0].payload.success is True
    finally:
        await adapter.stop()
        await bus.stop()


async def test_simulated_output_adapter_confirms_all_actions(
    make_bus: Callable[..., AsyncioMessageBus],
    logger: StructuredLogger,
) -> None:
    bus = make_bus()
    adapter = SimulatedOutputDeviceAdapter(
        bus=bus,
        logger=logger,
        device_id="terminal",
    )
    completed: list[ActionCompletedEvent] = []

    async def handler(event: Event) -> None:
        assert isinstance(event, ActionCompletedEvent)
        completed.append(event)

    bus.subscribe(frozenset({EventType.ACTION_COMPLETED}), handler)
    await bus.start()
    await adapter.start()
    try:
        commands = (
            ActionCommand(
                action_type=ActionType.OPEN_DOOR,
                target_id="terminal",
                parameters={"bin": "recyclable"},
            ),
            ActionCommand(
                action_type=ActionType.VOICE_PROMPT,
                target_id="terminal",
                parameters={"text": "请投入可回收物投放口。"},
            ),
            ActionCommand(
                action_type=ActionType.RECORD,
                target_id="terminal",
                parameters={"classification": "recyclable"},
            ),
        )
        await bus.publish(
            ActionRequestedEvent(
                source="test",
                payload=ActionRequestedPayload(commands=commands),
            )
        )
        await bus.join()

        assert len(completed) == 3
        assert all(c.payload.success for c in completed)
    finally:
        await adapter.stop()
        await bus.stop()
