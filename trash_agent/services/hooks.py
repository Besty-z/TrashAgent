import asyncio

from ..core.bus import MessageBus, Subscription
from ..core.domain.enums import HookName, HookStatus
from ..core.events import (
    Event,
    HookCompletedEvent,
    HookCompletedPayload,
    HookRequestedEvent,
    HookRequestedPayload,
)
from ..core.hooks import HookInput, HookOutput
from ..extensions.registry import HookRegistry


class HookService:
    """通过事件分发钩子，插件能力不直接进入 Agent 决策调用链。"""

    name = "hook-service"

    def __init__(self, *, bus: MessageBus, registry: HookRegistry) -> None:
        self._bus = bus
        self._registry = registry
        self._subscription: Subscription | None = None

    async def start(self) -> None:
        if self._subscription is not None:
            return
        self._subscription = self._bus.subscribe(None, self._on_event)

    async def stop(self) -> None:
        if self._subscription is None:
            return
        self._bus.unsubscribe(self._subscription)
        self._subscription = None

    async def _on_event(self, event: Event) -> None:
        if isinstance(event, HookRequestedEvent):
            await self._dispatch_hook_request(event)
            return
        if isinstance(event, HookCompletedEvent):
            return

        for hook_name in self._registry.matching_hooks(event):
            await self._publish_hook_request(event, hook_name)

    async def _publish_hook_request(self, event: Event, hook_name: HookName) -> None:
        await self._bus.publish(
            HookRequestedEvent(
                correlation_id=event.correlation_id,
                source=self.name,
                payload=HookRequestedPayload(
                    hook_name=hook_name,
                    input=HookInput(
                        hook_name=hook_name,
                        correlation_id=event.correlation_id,
                        source_event_id=event.event_id,
                        data={"event": event.model_dump(mode="json")},
                    ),
                ),
            )
        )

    async def _dispatch_hook_request(self, event: HookRequestedEvent) -> None:
        output = await self._invoke(event.payload.hook_name, event)
        await self._bus.publish(
            HookCompletedEvent(
                correlation_id=event.correlation_id,
                source=self.name,
                payload=HookCompletedPayload(
                    request_event_id=event.event_id,
                    output=output,
                ),
            )
        )

    async def _invoke(self, hook_name: HookName, event: HookRequestedEvent) -> HookOutput:
        handler = self._registry.get(hook_name)
        if handler is None:
            return HookOutput(
                hook_name=hook_name,
                status=HookStatus.SKIPPED,
                reason="hook_not_registered",
            )

        timeout = self._registry.timeout_for(hook_name)
        try:
            coroutine = handler(event.payload.input)
            output = (
                await asyncio.wait_for(coroutine, timeout=timeout)
                if timeout is not None
                else await coroutine
            )
            if not isinstance(output, HookOutput):
                raise TypeError("钩子必须返回 HookOutput")
            if output.hook_name != hook_name:
                raise ValueError("钩子返回的 hook_name 与请求不一致")
            return output
        except asyncio.TimeoutError:
            return HookOutput(
                hook_name=hook_name,
                status=HookStatus.FAILED,
                reason="hook_timeout",
            )
        except Exception as exc:
            return HookOutput(
                hook_name=hook_name,
                status=HookStatus.FAILED,
                reason=f"{type(exc).__name__}: {exc}"[:500],
            )
