"""输出设备适配器边界；具体实现通过事件总线消费动作指令。"""

from .base import OutputDeviceAdapter
from .simulated import SimulatedOutputDeviceAdapter

__all__ = ["OutputDeviceAdapter", "SimulatedOutputDeviceAdapter"]
