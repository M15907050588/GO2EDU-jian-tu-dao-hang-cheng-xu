from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
import hashlib
import json
import uuid


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(data: dict[str, Any]) -> str:
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass
class Waypoint:
    x: float
    y: float
    name: str = ""


@dataclass
class MapDocument:
    map_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = "新地图"
    version: int = 1
    width: int = 20
    height: int = 14
    resolution_m: float = 0.25
    origin: str = "离线演示坐标系"
    created_at: str = field(default_factory=now_iso)
    source: str = "software_simulation"
    checksum: str = ""

    def payload(self) -> dict[str, Any]:
        result = asdict(self)
        result.pop("checksum")
        return result

    def seal(self) -> None:
        self.checksum = digest(self.payload())

    def validate(self) -> list[str]:
        errors = []
        if not self.name.strip():
            errors.append("地图名称不能为空")
        if self.width < 2 or self.height < 2:
            errors.append("地图尺寸至少为 2 × 2")
        if self.resolution_m <= 0:
            errors.append("地图分辨率必须大于 0")
        if self.source != "software_simulation":
            errors.append("仅接受离线软件仿真来源的地图")
        expected = digest(self.payload())
        if self.checksum != expected:
            errors.append("地图完整性校验失败")
        return errors


@dataclass
class SafetyConfig:
    battery_start_min_percent: float | None = None
    battery_return_percent: float | None = None
    battery_min_return_reserve_percent: float | None = None
    obstacle_wait_seconds: int | None = None
    obstacle_replan_limit: int | None = None
    obstacle_replan_seconds: int | None = None

    def validate(self) -> list[str]:
        errors = []
        values = (
            ("启动电量门槛", self.battery_start_min_percent),
            ("低电量返航门槛", self.battery_return_percent),
            ("返航电量余量", self.battery_min_return_reserve_percent),
        )
        for label, value in values:
            if value is None:
                errors.append(f"{label}尚未配置")
            elif not 0 <= value <= 100:
                errors.append(f"{label}必须在 0 到 100 之间")
        if self.battery_start_min_percent is not None and self.battery_return_percent is not None:
            if self.battery_start_min_percent < self.battery_return_percent:
                errors.append("启动电量门槛不能低于低电量返航门槛")
        for label, value in (
            ("障碍等待时长", self.obstacle_wait_seconds),
            ("障碍重规划次数", self.obstacle_replan_limit),
            ("障碍重规划时限", self.obstacle_replan_seconds),
        ):
            if value is None:
                errors.append(f"{label}尚未配置")
            elif value < 0:
                errors.append(f"{label}不能为负数")
        return errors


@dataclass
class TaskDocument:
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = "巡检任务"
    version: int = 1
    map_id: str = ""
    map_version: int = 0
    waypoints: list[Waypoint] = field(default_factory=list)
    return_point: Waypoint | None = None
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    created_at: str = field(default_factory=now_iso)

    def validate(self, map_doc: MapDocument | None) -> list[str]:
        errors = []
        if map_doc is None:
            return ["尚未加载地图"]
        errors.extend(map_doc.validate())
        if self.map_id != map_doc.map_id or self.map_version != map_doc.version:
            errors.append("任务绑定的地图标识或版本与当前地图不匹配")
        if not self.waypoints:
            errors.append("至少需要一个巡航点")
        if self.return_point is None:
            errors.append("返航点尚未设置")
        for index, point in enumerate(self.waypoints, start=1):
            if not (0 <= point.x <= map_doc.width - 1 and 0 <= point.y <= map_doc.height - 1):
                errors.append(f"巡航点 {index} 超出地图范围")
        if self.return_point and not (
            0 <= self.return_point.x <= map_doc.width - 1
            and 0 <= self.return_point.y <= map_doc.height - 1
        ):
            errors.append("返航点超出地图范围")
        errors.extend(self.safety.validate())
        return errors

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "name": self.name,
            "version": self.version,
            "map_id": self.map_id,
            "map_version": self.map_version,
            "waypoints": [asdict(point) for point in self.waypoints],
            "return_point": asdict(self.return_point) if self.return_point else None,
            "safety": asdict(self.safety),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskDocument":
        safety_data = data.get("safety", {})
        allowed = SafetyConfig.__dataclass_fields__.keys()
        safety = SafetyConfig(**{key: safety_data.get(key) for key in allowed})
        return cls(
            task_id=data["task_id"],
            name=data["name"],
            version=int(data["version"]),
            map_id=data["map_id"],
            map_version=int(data["map_version"]),
            waypoints=[Waypoint(**point) for point in data.get("waypoints", [])],
            return_point=Waypoint(**data["return_point"]) if data.get("return_point") else None,
            safety=safety,
            created_at=data["created_at"],
        )
