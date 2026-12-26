from datetime import datetime, timezone
from enum import StrEnum
from typing import Literal, TypeAlias
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

from .domain.enums import ActionType, HealthStatus, HookName, HookStatus, RunMode, SensorModality
from .hooks import HookInput, HookOutput
from .models import ActionCommand


class EventType(StrEnum):
    """所有跨模块消息必须在此登记，避免使用隐式字符串协议。"""

    SYSTEM_STARTED = "system.started"
    SYSTEM_STOPPED = "system.stopped"
    SENSOR_FRAME_RECEIVED = "sensor.frame_received"
    PERCEPTION_NORMALIZED = "perception.normalized"
    ACTION_REQUESTED = "action.requested"
    ACTION_COMPLETED = "action.completed"
    HEALTH_CHECK_REQUESTED = "health.check_requested"
    HEALTH_CHECK_COMPLETED = "health.check_completed"
    METRIC_RECORDED = "metric.recorded"
    ERROR_REPORTED = "error.reported"
    HOOK_REQUESTED = "hook.requested"
    HOOK_COMPLETED = "hook.completed"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class EventBase(BaseModel):
    """统一事件信封，追踪信息与业务载荷分离。"""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID = Field(default_factory=uuid4)
    event_type: EventType
    schema_version: int = Field(default=1, ge=1)
    occurred_at: datetime = Field(default_factory=_utc_now)
    correlation_id: UUID = Field(default_factory=uuid4)
    source: str = Field(min_length=1, max_length=128)
    payload: JsonValue

    @field_validator("occurred_at")
    @classmethod
    def _require_aware_datetime(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at 必须包含时区")
        return value.astimezone(timezone.utc)


class _Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SystemStartedPayload(_Payload):
    terminal_id: str = Field(min_length=1, max_length=128)
    run_mode: RunMode


class SystemStoppedPayload(_Payload):
    terminal_id: str = Field(min_length=1, max_length=128)
    reason: str = Field(default="shutdown", max_length=200)


class SensorFramePayload(_Payload):
    sensor_id: str = Field(min_length=1, max_length=128)
    modality: SensorModality
    sequence: int = Field(ge=0)
    observed_at: datetime
    data: dict[str, JsonValue]
    metadata: dict[str, str] = Field(default_factory=dict)

    @field_validator("observed_at")
    @classmethod
    def _require_aware_datetime(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("observed_at 必须包含时区")
        return value.astimezone(timezone.utc)


class PerceptionPayload(_Payload):
    source_event_id: UUID
    sensor_id: str = Field(min_length=1, max_length=128)
    modality: SensorModality
    observed_at: datetime
    attributes: dict[str, JsonValue]
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ActionRequestedPayload(_Payload):
    perception_event_id: UUID | None = None
    commands: tuple[ActionCommand, ...] = ()


class ActionCompletedPayload(_Payload):
    command_id: UUID
    action_type: ActionType
    success: bool
    detail: str | None = Field(default=None, max_length=500)


class HealthCheckRequestedPayload(_Payload):
    requested_by: str = Field(min_length=1, max_length=128)


class HealthCheckCompletedPayload(_Payload):
    terminal_id: str = Field(min_length=1, max_length=128)
    status: HealthStatus
    checks: dict[str, str] = Field(default_factory=dict)


class MetricRecordedPayload(_Payload):
    name: str = Field(min_length=1, max_length=128)
    value: float
    tags: dict[str, str] = Field(default_factory=dict)


class ErrorReportedPayload(_Payload):
    component: str = Field(min_length=1, max_length=128)
    error_type: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=1000)
    original_event_id: UUID | None = None
    context: dict[str, JsonValue] = Field(default_factory=dict)


class HookRequestedPayload(_Payload):
    hook_name: HookName
    input: HookInput


class HookCompletedPayload(_Payload):
    request_event_id: UUID
    output: HookOutput


class SystemStartedEvent(EventBase):
    event_type: Literal[EventType.SYSTEM_STARTED] = EventType.SYSTEM_STARTED
    payload: SystemStartedPayload


class SystemStoppedEvent(EventBase):
    event_type: Literal[EventType.SYSTEM_STOPPED] = EventType.SYSTEM_STOPPED
    payload: SystemStoppedPayload


class SensorFrameReceivedEvent(EventBase):
    event_type: Literal[EventType.SENSOR_FRAME_RECEIVED] = EventType.SENSOR_FRAME_RECEIVED
    payload: SensorFramePayload


class PerceptionNormalizedEvent(EventBase):
    event_type: Literal[EventType.PERCEPTION_NORMALIZED] = EventType.PERCEPTION_NORMALIZED
    payload: PerceptionPayload


class ActionRequestedEvent(EventBase):
    event_type: Literal[EventType.ACTION_REQUESTED] = EventType.ACTION_REQUESTED
    payload: ActionRequestedPayload


class ActionCompletedEvent(EventBase):
    event_type: Literal[EventType.ACTION_COMPLETED] = EventType.ACTION_COMPLETED
    payload: ActionCompletedPayload


class HealthCheckRequestedEvent(EventBase):
    event_type: Literal[EventType.HEALTH_CHECK_REQUESTED] = EventType.HEALTH_CHECK_REQUESTED
    payload: HealthCheckRequestedPayload


class HealthCheckCompletedEvent(EventBase):
    event_type: Literal[EventType.HEALTH_CHECK_COMPLETED] = EventType.HEALTH_CHECK_COMPLETED
    payload: HealthCheckCompletedPayload


class MetricRecordedEvent(EventBase):
    event_type: Literal[EventType.METRIC_RECORDED] = EventType.METRIC_RECORDED
    payload: MetricRecordedPayload


class ErrorReportedEvent(EventBase):
    event_type: Literal[EventType.ERROR_REPORTED] = EventType.ERROR_REPORTED
    payload: ErrorReportedPayload


class HookRequestedEvent(EventBase):
    event_type: Literal[EventType.HOOK_REQUESTED] = EventType.HOOK_REQUESTED
    payload: HookRequestedPayload


class HookCompletedEvent(EventBase):
    event_type: Literal[EventType.HOOK_COMPLETED] = EventType.HOOK_COMPLETED
    payload: HookCompletedPayload


Event: TypeAlias = (
    SystemStartedEvent
    | SystemStoppedEvent
    | SensorFrameReceivedEvent
    | PerceptionNormalizedEvent
    | ActionRequestedEvent
    | ActionCompletedEvent
    | HealthCheckRequestedEvent
    | HealthCheckCompletedEvent
    | MetricRecordedEvent
    | ErrorReportedEvent
    | HookRequestedEvent
    | HookCompletedEvent
)

EVENT_TYPE_TO_MODEL: dict[EventType, type[EventBase]] = {
    EventType.SYSTEM_STARTED: SystemStartedEvent,
    EventType.SYSTEM_STOPPED: SystemStoppedEvent,
    EventType.SENSOR_FRAME_RECEIVED: SensorFrameReceivedEvent,
    EventType.PERCEPTION_NORMALIZED: PerceptionNormalizedEvent,
    EventType.ACTION_REQUESTED: ActionRequestedEvent,
    EventType.ACTION_COMPLETED: ActionCompletedEvent,
    EventType.HEALTH_CHECK_REQUESTED: HealthCheckRequestedEvent,
    EventType.HEALTH_CHECK_COMPLETED: HealthCheckCompletedEvent,
    EventType.METRIC_RECORDED: MetricRecordedEvent,
    EventType.ERROR_REPORTED: ErrorReportedEvent,
    EventType.HOOK_REQUESTED: HookRequestedEvent,
    EventType.HOOK_COMPLETED: HookCompletedEvent,
}


def decode_event(document: dict[str, JsonValue]) -> Event:
    """按事件类型恢复强类型契约，供存储回放和跨进程扩展使用。"""

    raw_type = document.get("event_type")
    try:
        event_type = EventType(raw_type)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"未知事件类型: {raw_type!r}") from exc
    return EVENT_TYPE_TO_MODEL[event_type].model_validate(document)
