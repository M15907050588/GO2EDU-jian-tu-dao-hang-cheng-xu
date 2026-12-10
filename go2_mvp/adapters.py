from __future__ import annotations

from dataclasses import dataclass


class RobotAdapter:
    """硬件适配器契约；未实现前不得连接或发送控制命令。"""

    configured = False

    def connect(self) -> None:
        raise RuntimeError("真实 Go2 硬件适配器未配置，连接功能已禁用")

    def move_to(self, x: float, y: float) -> None:
        raise RuntimeError("真实 Go2 运动功能已禁用")

    def stop(self) -> None:
        raise RuntimeError("真实 Go2 停止接口未配置；请使用经验证的现场停止方式")


@dataclass
class SimulatorHealth:
    localization: bool = True
    sensors: bool = True
    controller: bool = True
    runtime_link: bool = True
    observation_link: bool = True
    emergency_stop: bool = False
    obstacle: bool = False
    battery_percent: float = 100.0


class OfflineSimulator:
    """只产生软件模拟状态，不访问网络或机器人。"""

    def __init__(self) -> None:
        self.health = SimulatorHealth()

    def reset(self) -> None:
        self.health = SimulatorHealth()
