from typing import ClassVar

from pydantic import JsonValue

from ..core.agent import Agent
from ..core.events import (
    Event,
    EventType,
    PerceptionNormalizedEvent,
    PerceptionPayload,
    SensorFramePayload,
    SensorFrameReceivedEvent,
)


class PerceptionAgent(Agent):
    """感知入口：把任意传感器帧归一化为统一的 PerceptionNormalizedEvent。"""

    name: ClassVar[str] = "perception-agent"
    subscribed_events: ClassVar[frozenset[EventType]] = frozenset(
        {EventType.SENSOR_FRAME_RECEIVED}
    )

    async def handle_event(self, event: Event) -> None:
        if not isinstance(event, SensorFrameReceivedEvent):
            return
        await self._on_sensor_frame(event)

    async def _on_sensor_frame(self, event: SensorFrameReceivedEvent) -> None:
        frame = event.payload
        attributes, confidence = self._normalize(frame)
        await self._bus.publish(
            PerceptionNormalizedEvent(
                correlation_id=event.correlation_id,
                source=self.name,
                payload=PerceptionPayload(
                    source_event_id=event.event_id,
                    sensor_id=frame.sensor_id,
                    modality=frame.modality,
                    observed_at=frame.observed_at,
                    attributes=attributes,
                    confidence=confidence,
                ),
            )
        )

    @staticmethod
    def _normalize(
        frame: SensorFramePayload,
    ) -> tuple[dict[str, JsonValue], float | None]:
        """当前归一化策略为字段透传，置信度单独抽取；后续可按模态注入策略。"""

        attributes: dict[str, JsonValue] = dict(frame.data)
        confidence: float | None = None
        raw = attributes.get("confidence")
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            confidence = max(0.0, min(1.0, float(raw)))
        return attributes, confidence
