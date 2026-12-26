from ...core.bus import MessageBus
from ...core.observability import StructuredLogger
from .base import SensorAdapter


class HardwareSensorAdapter(SensorAdapter):
    """硬件适配器骨架不绑定厂商 SDK，具体驱动在二期注入。"""

    def __init__(
        self,
        *,
        bus: MessageBus,
        logger: StructuredLogger,
        sensor_id: str,
        source: str,
    ) -> None:
        super().__init__(bus=bus, logger=logger, sensor_id=sensor_id)
        self._source = source
        self._running = False

    @property
    def source(self) -> str:
        return self._source

    async def start(self) -> None:
        # 当前仅验证适配器生命周期，不声明设备已连接。
        self._running = True
        self._logger.warning(
            "sensor.hardware_skeleton_started",
            sensor_id=self.sensor_id,
            source=self.source,
        )

    async def stop(self) -> None:
        self._running = False
