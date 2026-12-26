from typing import Any

from ...core.domain.enums import HookName, HookStatus, SensorModality, WasteCategory
from ...core.events import (
    ErrorReportedEvent,
    Event,
    EventType,
    PerceptionNormalizedEvent,
    SensorFrameReceivedEvent,
)
from ...core.hooks import HookInput, HookOutput
from .._coerce import as_bool, as_float, as_int, as_str
from ..registry import HookRegistry

# 业务阈值，后续可下沉到配置；当前保持纯处理器，不读取全局状态。
_PRESENCE_DISTANCE_CM = 120.0
_TEAR_SCORE_THRESHOLD = 0.5
_DEFAULT_BASE_POINTS = 10

_CLASSIFICATION_TEXTS = {
    WasteCategory.RECYCLABLE.value: "请投入可回收物投放口。",
    WasteCategory.HAZARDOUS.value: "请投入有害垃圾投放口。",
    WasteCategory.KITCHEN.value: "请投入厨余垃圾投放口。",
    WasteCategory.OTHER.value: "请投入其他垃圾投放口。",
}
_DEFAULT_GUIDANCE_TEXT = "请正确分类后再投放。"


def _trigger_event(request: HookInput) -> dict[str, Any] | None:
    raw = request.data.get("event")
    return raw if isinstance(raw, dict) else None


def _event_payload(request: HookInput) -> dict[str, Any]:
    event = _trigger_event(request)
    if event is None:
        return {}
    payload = event.get("payload")
    return payload if isinstance(payload, dict) else {}


def _frame_data(request: HookInput) -> dict[str, Any]:
    data = _event_payload(request).get("data")
    return data if isinstance(data, dict) else {}


def _attributes(request: HookInput) -> dict[str, Any]:
    attributes = _event_payload(request).get("attributes")
    return attributes if isinstance(attributes, dict) else {}


async def human_presence_wakeup(request: HookInput) -> HookOutput:
    """人体感应唤醒：有人靠近则返回唤醒结果，否则跳过。"""

    frame = _frame_data(request)
    present = as_bool(frame.get("present"))
    distance = as_float(frame.get("distance_cm"))
    if not present and (distance is None or distance > _PRESENCE_DISTANCE_CM):
        return HookOutput(
            hook_name=HookName.HUMAN_PRESENCE_WAKEUP,
            status=HookStatus.SKIPPED,
            reason="no_presence",
        )
    return HookOutput(
        hook_name=HookName.HUMAN_PRESENCE_WAKEUP,
        status=HookStatus.SUCCESS,
        data={"wakeup": True, "presence": True},
    )


async def bag_tear_detection(request: HookInput) -> HookOutput:
    """破袋识别：根据破袋标志或破损得分返回检测结果。"""

    frame = _frame_data(request)
    score = as_float(frame.get("tear_score"))
    torn = as_bool(frame.get("torn")) or (
        score is not None and score >= _TEAR_SCORE_THRESHOLD
    )
    return HookOutput(
        hook_name=HookName.BAG_TEAR_DETECTION,
        status=HookStatus.SUCCESS,
        data={"torn": torn, "score": score if score is not None else 0.0},
    )


async def points(request: HookInput) -> HookOutput:
    """积分：正确投放时按基础分与奖励分累加，错误投放跳过。"""

    attributes = _attributes(request)
    if not as_bool(attributes.get("correct_deposit"), default=True):
        return HookOutput(
            hook_name=HookName.POINTS,
            status=HookStatus.SKIPPED,
            reason="incorrect_deposit",
        )
    base = as_int(attributes.get("base_points"), _DEFAULT_BASE_POINTS)
    bonus = as_int(attributes.get("bonus_points"), 0)
    return HookOutput(
        hook_name=HookName.POINTS,
        status=HookStatus.SUCCESS,
        data={"points": base + bonus},
    )


async def tts(request: HookInput) -> HookOutput:
    """语音播报：按分类结果生成引导话术，结果由输出消费端执行。"""

    classification = as_str(_attributes(request).get("classification"))
    text = _CLASSIFICATION_TEXTS.get(classification, _DEFAULT_GUIDANCE_TEXT)
    return HookOutput(
        hook_name=HookName.TTS,
        status=HookStatus.SUCCESS,
        data={"text": text},
    )


async def alarm(request: HookInput) -> HookOutput:
    """告警：把错误上报转换为告警指令，不直接操作任何告警设备。"""

    payload = _event_payload(request)
    message = as_str(payload.get("message"), as_str(payload.get("error_type"), "unknown"))
    return HookOutput(
        hook_name=HookName.ALARM,
        status=HookStatus.SUCCESS,
        data={"level": "error", "message": message},
    )


def _is_human_presence_frame(event: Event) -> bool:
    return (
        isinstance(event, SensorFrameReceivedEvent)
        and event.payload.modality == SensorModality.HUMAN_PRESENCE
    )


def _is_camera_frame(event: Event) -> bool:
    return (
        isinstance(event, SensorFrameReceivedEvent)
        and event.payload.modality == SensorModality.CAMERA
    )


def _is_classified_perception(event: Event) -> bool:
    if not isinstance(event, PerceptionNormalizedEvent):
        return False
    classification = event.payload.attributes.get("classification")
    return isinstance(classification, str) and classification in _CLASSIFICATION_TEXTS


def _is_error(event: Event) -> bool:
    return isinstance(event, ErrorReportedEvent)


def register_default_hooks(
    registry: HookRegistry,
    *,
    timeout_seconds: float | None = None,
) -> None:
    """注册内置扩展能力，绑定触发事件与条件，不修改核心决策流。"""

    registry.register(
        HookName.HUMAN_PRESENCE_WAKEUP,
        human_presence_wakeup,
        trigger_events=frozenset({EventType.SENSOR_FRAME_RECEIVED}),
        condition=_is_human_presence_frame,
        timeout_seconds=timeout_seconds,
    )
    registry.register(
        HookName.BAG_TEAR_DETECTION,
        bag_tear_detection,
        trigger_events=frozenset({EventType.SENSOR_FRAME_RECEIVED}),
        condition=_is_camera_frame,
        timeout_seconds=timeout_seconds,
    )
    registry.register(
        HookName.POINTS,
        points,
        trigger_events=frozenset({EventType.PERCEPTION_NORMALIZED}),
        condition=_is_classified_perception,
        timeout_seconds=timeout_seconds,
    )
    registry.register(
        HookName.TTS,
        tts,
        trigger_events=frozenset({EventType.PERCEPTION_NORMALIZED}),
        condition=_is_classified_perception,
        timeout_seconds=timeout_seconds,
    )
    registry.register(
        HookName.ALARM,
        alarm,
        trigger_events=frozenset({EventType.ERROR_REPORTED}),
        condition=_is_error,
        timeout_seconds=timeout_seconds,
    )
