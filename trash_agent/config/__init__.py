"""环境配置是组合根的输入，不向 core 传播具体环境细节。"""

from .settings import Settings

__all__ = ["Settings"]
