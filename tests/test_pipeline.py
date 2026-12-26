from pathlib import Path

from trash_agent.app import Application
from trash_agent.config.settings import Settings
from trash_agent.core.domain.enums import ActionType, RunMode, SensorModality
from trash_agent.core.events import (
    ActionCompletedEvent,
    ActionRequestedEvent,
    Event,
    EventType,
)


async def _inject_camera_frame(
    app: Application,
    classification: str,
    confidence: float,
) -> None:
    await app.sensor_adapter.emit_sample(
        modality=SensorModality.CAMERA,
        data={"classification": classification, "confidence": confidence},
    )


def _action_types(actions: list[ActionRequestedEvent]) -> set[ActionType]:
    return {command.action_type for event in actions for command in event.payload.commands}


async def test_classified_frame_runs_full_loop(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        run_mode=RunMode.SIMULATION,
        sqlite_path=tmp_path / "events.db",
    )
    app = Application(settings)
    actions: list[ActionRequestedEvent] = []
    completed: list[ActionCompletedEvent] = []

    async def action_handler(event: Event) -> None:
        assert isinstance(event, ActionRequestedEvent)
        actions.append(event)

    async def completed_handler(event: Event) -> None:
        assert isinstance(event, ActionCompletedEvent)
        completed.append(event)

    app.bus.subscribe(frozenset({EventType.ACTION_REQUESTED}), action_handler)
    app.bus.subscribe(frozenset({EventType.ACTION_COMPLETED}), completed_handler)
    await app.start()
    try:
        await _inject_camera_frame(app, "recyclable", 0.95)
        await app.bus.join()

        types = _action_types(actions)
        # 决策层：开门 + 记录；钩子层：TTS 语音引导。
        assert ActionType.OPEN_DOOR in types
        assert ActionType.RECORD in types
        assert ActionType.VOICE_PROMPT in types

        # 模拟输出设备已执行每个动作，形成完整闭环。
        assert len(completed) == len(types)
        assert all(c.payload.success for c in completed)
    finally:
        await app.stop()


async def test_unrecognized_frame_emits_alarm_without_door(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        run_mode=RunMode.SIMULATION,
        sqlite_path=tmp_path / "events.db",
    )
    app = Application(settings)
    actions: list[ActionRequestedEvent] = []

    async def action_handler(event: Event) -> None:
        assert isinstance(event, ActionRequestedEvent)
        actions.append(event)

    app.bus.subscribe(frozenset({EventType.ACTION_REQUESTED}), action_handler)
    await app.start()
    try:
        await _inject_camera_frame(app, "gold", 0.9)
        await app.bus.join()

        types = _action_types(actions)
        assert ActionType.ALARM in types
        assert ActionType.OPEN_DOOR not in types
    finally:
        await app.stop()
