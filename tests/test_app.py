from pathlib import Path

import pytest

from trash_agent.adapters.sensors.hardware import HardwareSensorAdapter
from trash_agent.adapters.sensors.simulated import SimulatedSensorAdapter
from trash_agent.app import Application
from trash_agent.config.settings import Settings
from trash_agent.core.domain.enums import RunMode
from trash_agent.core.events import Event, EventType, SystemStartedEvent, SystemStoppedEvent


@pytest.mark.parametrize(
    ("mode", "adapter_type"),
    [
        (RunMode.SIMULATION, SimulatedSensorAdapter),
        (RunMode.HARDWARE, HardwareSensorAdapter),
    ],
)
async def test_application_selects_adapter_by_mode(
    tmp_path: Path,
    mode: RunMode,
    adapter_type: type[SimulatedSensorAdapter] | type[HardwareSensorAdapter],
) -> None:
    settings = Settings(
        _env_file=None,
        run_mode=mode,
        sqlite_path=tmp_path / "events.db",
    )
    application = Application(settings)

    assert isinstance(application.sensor_adapter, adapter_type)


async def test_application_lifecycle_events_are_persisted(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        run_mode=RunMode.SIMULATION,
        sqlite_path=tmp_path / "events.db",
    )
    application = Application(settings)
    events: list[Event] = []

    async def lifecycle_handler(event: Event) -> None:
        events.append(event)

    application.bus.subscribe(
        frozenset({EventType.SYSTEM_STARTED, EventType.SYSTEM_STOPPED}),
        lifecycle_handler,
    )

    await application.start()
    assert application.bus.running
    assert application.perception_agent.running
    assert application.decision_agent.running
    assert application.monitor_agent.running

    await application.stop()

    assert [event.event_type for event in events] == [
        EventType.SYSTEM_STARTED,
        EventType.SYSTEM_STOPPED,
    ]
    assert isinstance(events[0], SystemStartedEvent)
    assert isinstance(events[1], SystemStoppedEvent)
    for event in events:
        stored = await application.repository.get(event.event_id)
        assert stored is not None
        assert stored.event_id == event.event_id

    assert not application.bus.running
    assert not application.perception_agent.running
    assert not application.decision_agent.running
    assert not application.monitor_agent.running
