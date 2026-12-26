"""内置扩展钩子：纯处理器与默认注册配置，不进入核心决策调用链。"""

from .defaults import (
    alarm,
    bag_tear_detection,
    human_presence_wakeup,
    points,
    register_default_hooks,
    tts,
)

__all__ = [
    "alarm",
    "bag_tear_detection",
    "human_presence_wakeup",
    "points",
    "register_default_hooks",
    "tts",
]
