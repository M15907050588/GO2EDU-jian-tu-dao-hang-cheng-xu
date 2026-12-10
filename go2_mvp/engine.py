from __future__ import annotations

from datetime import datetime, timezone
import time
import uuid
from typing import Callable

from .adapters import OfflineSimulator
from .models import TaskDocument
from .storage import append_run_event


STATES = ("未准备", "建图中", "待执行", "巡航中", "返航中", "已完成", "故障停止")


class PatrolEngine:
    def __init__(self, simulator: OfflineSimulator, on_update: Callable[[str, str], None]) -> None:
        self.simulator = simulator
        self.on_update = on_update
        self.state = "待执行"
        self.task: TaskDocument | None = None
        self.run_id: str | None = None
        self.index = 0
        self.timer_id = None
        self.root = None
        self.obstacle_replans = 0
        self.obstacle_started_at: float | None = None

    def _record(self, event: str, detail: str = "") -> None:
        if self.run_id:
            append_run_event(self.run_id, {
                "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "state": self.state,
                "event": event,
                "detail": detail,
                "run_id": self.run_id,
                "task_id": self.task.task_id if self.task else None,
                "task_version": self.task.version if self.task else None,
                "map_id": self.task.map_id if self.task else None,
                "map_version": self.task.map_version if self.task else None,
            })
        self.on_update(self.state, detail or event)

    def start(self, task: TaskDocument, root) -> None:
        self.task = task
        self.root = root
        self.run_id = str(uuid.uuid4())
        self.index = 0
        self.obstacle_replans = 0
        self.obstacle_started_at = None
        self.state = "巡航中"
        self._record("simulator_started", "离线仿真运行；未连接机器人")
        self.timer_id = root.after(900, self._step)

    def _fault(self, reason: str) -> None:
        if self.timer_id is not None and self.root:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None
        self.state = "故障停止"
        self._record(reason, "仿真状态机已锁存故障，未向硬件发送命令")

    def stop(self) -> None:
        self._fault("operator_stop")

    def _step(self) -> None:
        health = self.simulator.health
        if health.emergency_stop:
            self._fault("emergency_stop")
            return
        if not all((health.localization, health.sensors, health.controller, health.runtime_link)):
            self._fault("required_dependency_unhealthy")
            return
        if not health.observation_link:
            self._fault("observation_link_lost")
            return
        if self.state == "巡航中" and health.battery_percent <= self.task.safety.battery_return_percent:
            if health.battery_percent < self.task.safety.battery_min_return_reserve_percent:
                self._fault("low_battery_return_not_feasible")
                return
            self.state = "返航中"
            self._record("low_battery_return", f"模拟电量 {health.battery_percent:.0f}%")
            self.timer_id = self.root.after(900, self._step)
            return
        if health.obstacle:
            if self.obstacle_started_at is None:
                self.obstacle_started_at = time.monotonic()
            elapsed = time.monotonic() - self.obstacle_started_at
            if elapsed >= self.task.safety.obstacle_replan_seconds:
                self._fault("return_path_blocked" if self.state == "返航中" else "obstacle_blocked")
                return
            if self.obstacle_replans >= self.task.safety.obstacle_replan_limit:
                self._fault("return_path_blocked" if self.state == "返航中" else "obstacle_blocked")
                return
            self.obstacle_replans += 1
            self._record("obstacle_waiting", f"模拟有限等待与预算消耗 {self.obstacle_replans}/{self.task.safety.obstacle_replan_limit}，已用 {elapsed:.1f}/{self.task.safety.obstacle_replan_seconds} 秒；未执行真实路径规划")
            self.timer_id = self.root.after(max(500, min(self.task.safety.obstacle_wait_seconds * 1000, 5000)), self._step)
            return
        self.obstacle_started_at = None
        self.obstacle_replans = 0
        if self.state == "巡航中":
            if self.index < len(self.task.waypoints):
                self.index += 1
                self._record("waypoint_reached", f"模拟完成巡航点 {self.index}/{len(self.task.waypoints)}")
                self.timer_id = self.root.after(900, self._step)
                return
            self.state = "返航中"
            self._record("cruise_complete", "所有巡航点已在仿真中完成")
        elif self.state == "返航中":
            self.state = "已完成"
            self._record("return_point_reached", "仿真到达返航点；不代表真实建图或真机返航")
            return
        self.timer_id = self.root.after(900, self._step)
