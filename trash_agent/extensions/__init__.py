"""扩展注册与组合入口，具体插件不进入 core。"""

from .hook_consumer import HookActionConsumer
from .hooks import register_default_hooks
from .registry import HookRegistry

__all__ = ["HookActionConsumer", "HookRegistry", "register_default_hooks"]
