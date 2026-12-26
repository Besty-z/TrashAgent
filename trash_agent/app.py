import asyncio
import logging

from .adapters.observability.logging import StandardStructuredLogger
from .adapters.observability.metrics import InMemoryMetricsSink
from .adapters.outputs.base import OutputDeviceAdapter
from .adapters.outputs.simulated import SimulatedOutputDeviceAdapter
from .adapters.sensors.base import SensorAdapter
from .adapters.sensors.hardware import HardwareSensorAdapter
from .adapters.sensors.simulated import SimulatedSensorAdapter
from .agents.decision import DecisionAgent
from .agents.monitor import MonitorAgent
from .agents.perception import PerceptionAgent
from .config.settings import Settings
from .core.agent import Agent
from .core.bus import AsyncioMessageBus
from .core.domain.enums import RunMode
from .core.events import (
    SystemStartedEvent,
    SystemStartedPayload,
    SystemStoppedEvent,
    SystemStoppedPayload,
)
from .extensions.hook_consumer import HookActionConsumer
from .extensions.hooks import register_default_hooks
from .extensions.registry import HookRegistry
from .services.event_store import EventStoreService
from .services.hooks import HookService
from .storage.sqlite.repository import SqliteEventRepository


class Application:
    """组合根负责创建并连接抽象，业务模块之间不持有具体引用。"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.logger = StandardStructuredLogger(logging.getLogger("trash_agent"))
        self.metrics = InMemoryMetricsSink()
        self.bus = AsyncioMessageBus(
            logger=self.logger,
            metrics=self.metrics,
            queue_size=settings.bus_queue_size,
            handler_timeout_seconds=settings.handler_timeout_seconds,
        )
        self.repository = SqliteEventRepository(settings.sqlite_path)
        self.hook_registry = HookRegistry()
        register_default_hooks(
            self.hook_registry,
            timeout_seconds=settings.hook_timeout_seconds,
        )

        self.event_store = EventStoreService(
            bus=self.bus,
            repository=self.repository,
            logger=self.logger,
            metrics=self.metrics,
        )
        self.hook_service = HookService(
            bus=self.bus,
            registry=self.hook_registry,
        )
        self.hook_consumer = HookActionConsumer(bus=self.bus)
        self.perception_agent = PerceptionAgent(self.bus)
        self.decision_agent = DecisionAgent(self.bus)
        self.monitor_agent = MonitorAgent(self.bus)
        self.sensor_adapter = self._create_sensor_adapter()
        self.output_adapters: list[OutputDeviceAdapter] = self._create_output_adapters()
        self._agents: tuple[Agent, ...] = (
            self.perception_agent,
            self.decision_agent,
            self.monitor_agent,
        )
        self._started = False

    def _create_sensor_adapter(self) -> SensorAdapter:
        if self.settings.run_mode == RunMode.SIMULATION:
            return SimulatedSensorAdapter(
                bus=self.bus,
                logger=self.logger,
                sensor_id=self.settings.terminal_id,
            )

        return HardwareSensorAdapter(
            bus=self.bus,
            logger=self.logger,
            sensor_id=self.settings.terminal_id,
            source=self.settings.sensor_source,
        )

    def _create_output_adapters(self) -> list[OutputDeviceAdapter]:
        if self.settings.run_mode == RunMode.SIMULATION:
            return [
                SimulatedOutputDeviceAdapter(
                    bus=self.bus,
                    logger=self.logger,
                    device_id="terminal",
                )
            ]
        # 硬件模式的真实输出设备在后续迭代接入具体驱动。
        return []

    async def start(self) -> None:
        if self._started:
            return

        try:
            await self.repository.initialize()
            await self.bus.start()
            await self.event_store.start()
            await self.hook_service.start()
            await self.hook_consumer.start()
            for agent in self._agents:
                await agent.start()
            for adapter in self.output_adapters:
                await adapter.start()
            await self.sensor_adapter.start()
            await self.bus.publish(
                SystemStartedEvent(
                    source="application",
                    payload=SystemStartedPayload(
                        terminal_id=self.settings.terminal_id,
                        run_mode=self.settings.run_mode,
                    ),
                )
            )
            self._started = True
        except Exception:
            await self._shutdown()
            raise

    async def stop(self) -> None:
        if not self._started:
            return
        try:
            await self.bus.publish(
                SystemStoppedEvent(
                    source="application",
                    payload=SystemStoppedPayload(
                        terminal_id=self.settings.terminal_id,
                    ),
                )
            )
            await self.bus.join()
        finally:
            await self._shutdown()

    async def run(self, stop_event: asyncio.Event) -> None:
        await self.start()
        try:
            await stop_event.wait()
        finally:
            await self.stop()

    async def _shutdown(self) -> None:
        try:
            await self.sensor_adapter.stop()
            for adapter in reversed(self.output_adapters):
                await adapter.stop()
            for agent in reversed(self._agents):
                await agent.stop()
            await self.hook_consumer.stop()
            await self.hook_service.stop()
            await self.event_store.stop()
        finally:
            try:
                await self.bus.stop()
            finally:
                self._started = False
