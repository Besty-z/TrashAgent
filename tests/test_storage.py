from pathlib import Path
from uuid import UUID, uuid4

from trash_agent.core.domain.enums import RunMode
from trash_agent.core.events import (
    SystemStartedEvent,
    SystemStartedPayload,
    decode_event,
)
from trash_agent.core.records import StoredEvent
from trash_agent.storage.sqlite.repository import SqliteEventRepository


def _event(*, correlation_id: UUID | None = None) -> SystemStartedEvent:
    return SystemStartedEvent(
        correlation_id=correlation_id or uuid4(),
        source="test",
        payload=SystemStartedPayload(terminal_id="terminal-test", run_mode=RunMode.SIMULATION),
    )


async def test_sqlite_repository_is_idempotent_and_queryable(tmp_path: Path) -> None:
    repository = SqliteEventRepository(tmp_path / "events.db")
    await repository.initialize()
    correlation_id = uuid4()
    event = _event(correlation_id=correlation_id)
    record = StoredEvent.from_event(event)

    await repository.add(record)
    await repository.add(record)

    stored = await repository.get(event.event_id)
    assert stored is not None
    assert stored.event_type == event.event_type
    assert decode_event(stored.document) == event

    records = await repository.list_by_correlation(correlation_id)
    assert len(records) == 1
    assert records[0].event_id == event.event_id


async def test_sqlite_repository_orders_events_by_correlation(tmp_path: Path) -> None:
    repository = SqliteEventRepository(tmp_path / "events.db")
    await repository.initialize()
    correlation_id = uuid4()
    first = _event(correlation_id=correlation_id)
    second = _event(correlation_id=correlation_id)
    unrelated = _event()

    await repository.add(StoredEvent.from_event(second))
    await repository.add(StoredEvent.from_event(unrelated))
    await repository.add(StoredEvent.from_event(first))

    records = await repository.list_by_correlation(correlation_id, limit=10)
    assert {record.event_id for record in records} == {first.event_id, second.event_id}
    assert len(await repository.list_by_correlation(correlation_id, limit=1)) == 1
    assert await repository.get(uuid4()) is None
