from typing import ClassVar

from ..core.agent import Agent
from ..core.events import Event


class MonitorAgent(Agent):
    """监控入口：订阅全量事件，后续扩展健康检查、指标和异常上报。"""

    name: ClassVar[str] = "monitor-agent"
    subscribed_events: ClassVar[None] = None

    async def handle_event(self, event: Event) -> None:
        await self._observe(event)

    async def _observe(self, event: Event) -> None:
        # 总线已统一输出事件日志和发布指标；业务健康逻辑不在此阶段实现。
        return None
