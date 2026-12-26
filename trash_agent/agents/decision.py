from typing import ClassVar

from ..core.agent import Agent
from ..core.domain.enums import ActionType, WasteCategory
from ..core.events import (
    ActionRequestedEvent,
    ActionRequestedPayload,
    Event,
    EventType,
    PerceptionNormalizedEvent,
    PerceptionPayload,
)
from ..core.models import ActionCommand

# 分类类别到投放口的映射；新增类别扩展 WasteCategory 并在此登记。
_BIN_BY_CATEGORY: dict[WasteCategory, str] = {
    WasteCategory.RECYCLABLE: "recyclable",
    WasteCategory.HAZARDOUS: "hazardous",
    WasteCategory.KITCHEN: "kitchen",
    WasteCategory.OTHER: "other",
}
_CONFIDENCE_THRESHOLD = 0.6
_TERMINAL_ID = "terminal"


def _coerce_category(value: object) -> WasteCategory | None:
    if isinstance(value, WasteCategory):
        return value
    try:
        return WasteCategory(value)
    except (TypeError, ValueError):
        return None


class DecisionAgent(Agent):
    """决策入口：基于感知结果输出标准动作事件，由输出适配器异步执行。"""

    name: ClassVar[str] = "decision-agent"
    subscribed_events: ClassVar[frozenset[EventType]] = frozenset(
        {EventType.PERCEPTION_NORMALIZED}
    )

    async def handle_event(self, event: Event) -> None:
        if not isinstance(event, PerceptionNormalizedEvent):
            return
        await self._on_perception(event)

    async def _on_perception(self, event: PerceptionNormalizedEvent) -> None:
        commands = self._decide(event.payload)
        if not commands:
            return
        await self._bus.publish(
            ActionRequestedEvent(
                correlation_id=event.correlation_id,
                source=self.name,
                payload=ActionRequestedPayload(
                    perception_event_id=event.event_id,
                    commands=tuple(commands),
                ),
            )
        )

    @staticmethod
    def _decide(perception: PerceptionPayload) -> tuple[ActionCommand, ...]:
        """规则决策：识别类别后决定开门、记录或告警；后续可替换为模型策略。"""

        attributes = perception.attributes
        if "classification" not in attributes:
            return ()

        category = _coerce_category(attributes["classification"])
        if category is None:
            return (
                ActionCommand(
                    action_type=ActionType.VOICE_PROMPT,
                    target_id=_TERMINAL_ID,
                    parameters={"text": "无法识别物品，请联系工作人员。"},
                ),
                ActionCommand(
                    action_type=ActionType.ALARM,
                    target_id=_TERMINAL_ID,
                    parameters={"level": "warning", "message": "unrecognized_item"},
                ),
            )

        if (
            perception.confidence is not None
            and perception.confidence < _CONFIDENCE_THRESHOLD
        ):
            return (
                ActionCommand(
                    action_type=ActionType.VOICE_PROMPT,
                    target_id=_TERMINAL_ID,
                    parameters={"text": "识别置信度较低，请重新投放。"},
                ),
            )

        bin_id = _BIN_BY_CATEGORY[category]
        return (
            ActionCommand(
                action_type=ActionType.OPEN_DOOR,
                target_id=_TERMINAL_ID,
                parameters={"bin": bin_id},
            ),
            ActionCommand(
                action_type=ActionType.RECORD,
                target_id=_TERMINAL_ID,
                parameters={"classification": category.value, "bin": bin_id},
            ),
        )
