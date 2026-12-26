from abc import ABC, abstractmethod
from collections.abc import Mapping
from datetime import datetime

from pydantic import JsonValue

from ...core.bus import MessageBus
from ...core.domain.enums import SensorModality
from ...core.events import SensorFramePayload, SensorFrameReceivedEvent
from ...core.observability import StructuredLogger


class SensorAdapter(ABC):
    """传感器边界：驱动读取与消息发布分离，核心 Agent 不感知硬件来源。"""

    def __init__(
        self,
        *,
        bus: MessageBus,
        logger: StructuredLogger,
        sensor_id: str,
    ) -> None:
        self._bus = bus
        self._logger = logger
        self._sensor_id = sensor_id

    @property
    def sensor_id(self) -> str:
        return self._sensor_id

    @property
    @abstractmethod
    def source(self) -> str:
        """来源标识只用于追踪，不承载厂商协议。"""

    @abstractmethod
    async def start(self) -> None:
        """建立驱动或模拟输入源，失败时不得伪造连接成功。"""

    @abstractmethod
    async def stop(self) -> None:
        """释放驱动资源，并停止向总线发布数据。"""

    async def publish_frame(
        self,
        *,
        modality: SensorModality,
        sequence: int,
        observed_at: datetime,
        data: Mapping[str, JsonValue],
        metadata: Mapping[str, str] | None = None,
    ) -> None:
        """所有传感器只通过统一事件接入，禁止直接调用 PerceptionAgent。"""

        event = SensorFrameReceivedEvent(
            source=f"sensor:{self.source}:{self.sensor_id}",
            payload=SensorFramePayload(
                sensor_id=self.sensor_id,
                modality=modality,
                sequence=sequence,
                observed_at=observed_at,
                data=dict(data),
                metadata=dict(metadata or {}),
            ),
        )
        await self._bus.publish(event)
