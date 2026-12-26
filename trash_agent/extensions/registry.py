from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TypeAlias

from ..core.domain.enums import HookName
from ..core.events import Event, EventType
from ..core.hooks import HookHandler

# 触发条件只读取事件，不修改事件，插件能力可据此精细化绑定。
HookTriggerCondition: TypeAlias = Callable[[Event], bool]


@dataclass(frozen=True)
class HookRegistration:
    """触发绑定属于注册配置，新增能力不需要修改核心决策流。"""

    handler: HookHandler
    trigger_events: frozenset[EventType]
    condition: HookTriggerCondition | None = None
    timeout_seconds: float | None = None


class HookRegistry:
    """显式注册表，新增能力不需要修改 Agent 决策骨架。"""

    def __init__(self) -> None:
        self._hooks: dict[HookName, HookRegistration] = {}

    def register(
        self,
        hook_name: HookName,
        handler: HookHandler,
        *,
        trigger_events: Iterable[EventType] = (),
        condition: HookTriggerCondition | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        if hook_name in self._hooks:
            raise ValueError(f"钩子已注册: {hook_name.value}")
        if timeout_seconds is not None and timeout_seconds <= 0:
            raise ValueError("timeout_seconds 必须大于 0")
        self._hooks[hook_name] = HookRegistration(
            handler=handler,
            trigger_events=frozenset(trigger_events),
            condition=condition,
            timeout_seconds=timeout_seconds,
        )

    def get(self, hook_name: HookName) -> HookHandler | None:
        registration = self._hooks.get(hook_name)
        return None if registration is None else registration.handler

    def timeout_for(self, hook_name: HookName) -> float | None:
        registration = self._hooks.get(hook_name)
        return None if registration is None else registration.timeout_seconds

    def hooks_for(self, event_type: EventType) -> tuple[HookName, ...]:
        return tuple(
            hook_name
            for hook_name, registration in self._hooks.items()
            if event_type in registration.trigger_events
        )

    def matching_hooks(self, event: Event) -> tuple[HookName, ...]:
        """按事件类型和触发条件筛选需要触发的钩子。"""

        return tuple(
            hook_name
            for hook_name, registration in self._hooks.items()
            if event.event_type in registration.trigger_events
            and (registration.condition is None or registration.condition(event))
        )
