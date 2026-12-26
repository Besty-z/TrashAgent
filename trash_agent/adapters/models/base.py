from abc import ABC, abstractmethod


class ModelAdapter(ABC):
    """模型端口只约定生命周期与健康检查，推理契约在业务需要时扩展。

    先稳定边界可以避免把具体模型 SDK、请求格式或凭据带入 core。
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """模型逻辑名，用于配置和观测，不代表厂商或固定型号。"""

    @abstractmethod
    async def health_check(self) -> bool:
        """检查模型服务是否可用，不执行分类推理。"""
