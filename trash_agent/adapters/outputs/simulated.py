from ...core.domain.enums import ActionType
from ...core.models import ActionCommand
from .base import OutputDeviceAdapter


class SimulatedOutputDeviceAdapter(OutputDeviceAdapter):
    """模拟输出设备：记录动作并即时确认完成，不操作任何真实硬件。"""

    name = "simulated-output"

    @property
    def supported_actions(self) -> frozenset[ActionType]:
        return frozenset(
            {
                ActionType.OPEN_DOOR,
                ActionType.VOICE_PROMPT,
                ActionType.ALARM,
                ActionType.RECORD,
            }
        )

    async def execute(self, command: ActionCommand) -> None:
        self._logger.info(
            "output.executed",
            action_type=command.action_type.value,
            target_id=command.target_id,
            parameters=command.parameters,
        )
