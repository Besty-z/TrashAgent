from collections.abc import Mapping
from datetime import datetime, timezone

from pydantic import JsonValue

from ...core.bus import MessageBus
from ...core.domain.enums import SensorModality
from ...core.observability import StructuredLogger
from .base import SensorAdapter


class SimulatedSensorAdapter(SensorAdapter):
    """模拟输入源只提供事件注入能力，不自动生成业务流程。"""

    def __init__(
        self,
        *,
        bus: MessageBus,
        logger: StructuredLogger,
        sensor_id: str,
    ) -> None:
        super().__init__(bus=bus, logger=logger, sensor_id=sensor_id)
        self._running = False
        self._sequence = 0

    @property
    def source(self) -> str:
        return "simulated"

    async def start(self) -> None:
        self._running = True
        self._logger.info(
            "sensor.started",
            sensor_id=self.sensor_id,
            source=self.source,
        )

    async def stop(self) -> None:
        self._running = False

    async def emit_sample(
        self,
        *,
        modality: SensorModality = SensorModality.GENERIC,
        data: Mapping[str, JsonValue],
        observed_at: datetime | None = None,
        metadata: Mapping[str, str] | None = None,
    ) -> None:
        if not self._running:
            raise RuntimeError("模拟传感器尚未启动")

        await self.publish_frame(
            modality=modality,
            sequence=self._sequence,
            observed_at=observed_at or datetime.now(timezone.utc),
            data=data,
            metadata=metadata,
        )
        self._sequence += 1
