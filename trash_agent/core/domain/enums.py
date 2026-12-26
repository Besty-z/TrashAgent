from enum import StrEnum


class RunMode(StrEnum):
    """运行模式只决定适配器选择，不改变领域契约。"""

    SIMULATION = "simulation"
    HARDWARE = "hardware"


class SensorModality(StrEnum):
    """感知模态与具体厂商解耦，新增传感器不需要修改核心流程。"""

    GENERIC = "generic"
    CAMERA = "camera"
    WEIGHT = "weight"
    HUMAN_PRESENCE = "human_presence"


class ActionType(StrEnum):
    """决策层只表达动作语义，不表达任何设备协议。"""

    OPEN_DOOR = "open_door"
    VOICE_PROMPT = "voice_prompt"
    ALARM = "alarm"
    RECORD = "record"


class WasteCategory(StrEnum):
    """垃圾分类四类别；新增类别需同步扩展决策映射与播报文案。"""

    RECYCLABLE = "recyclable"
    HAZARDOUS = "hazardous"
    KITCHEN = "kitchen"
    OTHER = "other"


class HealthStatus(StrEnum):
    """统一健康状态，避免监控模块绑定具体设备错误码。"""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


class HookName(StrEnum):
    """预留扩展点；新增能力优先扩展此契约和注册表。"""

    HUMAN_PRESENCE_WAKEUP = "human_presence_wakeup"
    BAG_TEAR_DETECTION = "bag_tear_detection"
    POINTS = "points"
    TTS = "tts"
    ALARM = "alarm"


class HookStatus(StrEnum):
    """钩子结果保持固定结构，调用方无需感知插件实现。"""

    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
