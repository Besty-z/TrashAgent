from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from trash_agent.core.domain.enums import RunMode
from trash_agent.core.events import (
    EventType,
    SystemStartedEvent,
    SystemStartedPayload,
    decode_event,
)


def _started_event(*, occurred_at: datetime | None = None) -> SystemStartedEvent:
    kwargs = {} if occurred_at is None else {"occurred_at": occurred_at}
    return SystemStartedEvent(
        source="test",
        payload=SystemStartedPayload(terminal_id="terminal-test", run_mode=RunMode.SIMULATION),
        **kwargs,
    )


def test_event_envelope_defaults_and_roundtrip() -> None:
    event = _started_event()

    assert event.event_type == EventType.SYSTEM_STARTED
    assert event.schema_version == 1
    assert event.occurred_at.utcoffset() == timedelta(0)
    assert decode_event(event.model_dump(mode="json")) == event


def test_event_datetime_is_normalized_to_utc() -> None:
    local_time = datetime(2026, 11, 28, 12, 0, tzinfo=timezone(timedelta(hours=8)))
    event = _started_event(occurred_at=local_time)

    assert event.occurred_at == local_time.astimezone(timezone.utc)


def test_event_rejects_naive_datetime() -> None:
    with pytest.raises(ValidationError):
        _started_event(occurred_at=datetime(2026, 11, 28, 12, 0))


def test_payload_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        SystemStartedPayload(
            terminal_id="terminal-test",
            run_mode=RunMode.SIMULATION,
            unexpected="value",
        )


def test_decode_event_rejects_unknown_type() -> None:
    document = _started_event().model_dump(mode="json")
    document["event_type"] = "unknown.event"

    with pytest.raises(ValueError, match="未知事件类型"):
        decode_event(document)


def test_correlation_id_can_link_events() -> None:
    correlation_id = uuid4()
    first = _started_event()
    second = SystemStartedEvent(
        correlation_id=correlation_id,
        source="test",
        payload=first.payload,
    )

    assert first.correlation_id != second.correlation_id
    assert second.correlation_id == correlation_id
