from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path

from .adapters import OfflineSimulator, RobotAdapter
from .engine import PatrolEngine
from .models import MapDocument, SafetyConfig, TaskDocument, Waypoint
from .storage import MAP_DIR, TASK_DIR, ensure_data_dirs, list_documents, load_map, load_task, save_map, save_task


class PatrolApp:
    def __init__(self, root: tk.Tk) -> None:
        ensure_data_dirs()
        self.root = root
        root.title("Go2 EDU 建图与巡检 | 离线 MVP")
        root.geometry("1180x780")
        root.minsize(980, 660)
        self.map_doc = MapDocument()
        self.task = TaskDocument(map_id=self.map_doc.map_id, map_version=self.map_doc.version)
        self.mode = tk.StringVar(value="waypoint")
        self.selected: tuple[str, int] | None = None
        self.simulator = OfflineSimulator()
        self.engine = PatrolEngine(self.simulator, self._engine_update)
        self._build()
        self._bind_task_map()
        self._draw_map()
        self._health_update()

    def _build(self) -> None:
        style = ttk.Style()
        style.configure("Title.TLabel", font=("Segoe UI", 16, "bold"))
        style.configure("Section.TLabel", font=("Segoe UI", 10, "bold"))
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="Go2 EDU 建图与巡检", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="软件仿真模式 · 硬件运动禁用", foreground="#a23b32").pack(side="right")

        body = ttk.Panedwindow(outer, orient="horizontal")
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body, padding=(0, 0, 10, 0))
        right = ttk.Frame(body, width=365)
        body.add(left, weight=3)
        body.add(right, weight=2)

        mapbar = ttk.Frame(left)
        mapbar.pack(fill="x", pady=(0, 8))
        ttk.Label(mapbar, text="地图", style="Section.TLabel").pack(side="left")
        self.map_name = tk.StringVar(value=self.map_doc.name)
        ttk.Entry(mapbar, textvariable=self.map_name, width=22).pack(side="left", padx=8)
        ttk.Button(mapbar, text="新建", command=self._new_map).pack(side="left", padx=2)
        ttk.Button(mapbar, text="保存", command=self._save_map).pack(side="left", padx=2)
        ttk.Button(mapbar, text="加载…", command=self._load_map_dialog).pack(side="left", padx=2)
        self.canvas = tk.Canvas(left, background="#f8faf9", highlightthickness=1, highlightbackground="#b8c4c0")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _event: self._draw_map())
        self.canvas.bind("<Button-1>", self._canvas_click)
        self.canvas.bind("<Button-3>", self._select_nearest)
        tools = ttk.Frame(left)
        tools.pack(fill="x", pady=8)
        ttk.Radiobutton(tools, text="添加巡航点", variable=self.mode, value="waypoint").pack(side="left")
        ttk.Radiobutton(tools, text="设置返航点", variable=self.mode, value="return").pack(side="left", padx=10)
        ttk.Button(tools, text="删除选中点", command=self._delete_selected).pack(side="left", padx=10)
        ttk.Label(tools, text="左键放置 · 右键选中").pack(side="right")

        taskbar = ttk.LabelFrame(left, text="任务与版本", padding=8)
        taskbar.pack(fill="x")
        self.task_name = tk.StringVar(value=self.task.name)
        ttk.Label(taskbar, text="任务名").grid(row=0, column=0, sticky="w")
        ttk.Entry(taskbar, textvariable=self.task_name, width=24).grid(row=0, column=1, sticky="w", padx=5)
        ttk.Button(taskbar, text="保存任务", command=self._save_task).grid(row=0, column=2, padx=4)
        ttk.Button(taskbar, text="加载任务…", command=self._load_task_dialog).grid(row=0, column=3, padx=4)
        self.version_label = ttk.Label(taskbar, text="")
        self.version_label.grid(row=1, column=0, columnspan=4, sticky="w", pady=(5, 0))

        safety = ttk.LabelFrame(right, text="策略门槛（现场验证前不得用于真机）", padding=9)
        safety.pack(fill="x")
        self.config_vars: dict[str, tk.StringVar] = {}
        fields = [
            ("battery_start_min_percent", "启动最低电量 %"),
            ("battery_return_percent", "低电量返航 %"),
            ("battery_min_return_reserve_percent", "最低返航余量 %"),
            ("obstacle_wait_seconds", "障碍等待秒"),
            ("obstacle_replan_limit", "重规划次数"),
            ("obstacle_replan_seconds", "重规划时限秒"),
        ]
        for row, (key, label) in enumerate(fields):
            ttk.Label(safety, text=label).grid(row=row, column=0, sticky="w", pady=2)
            variable = tk.StringVar()
            self.config_vars[key] = variable
            ttk.Entry(safety, textvariable=variable, width=11).grid(row=row, column=1, sticky="e", padx=4)
        ttk.Button(safety, text="应用策略", command=self._apply_config).grid(row=6, column=0, columnspan=2, sticky="ew", pady=(7, 0))

        preflight = ttk.LabelFrame(right, text="任务预检", padding=9)
        preflight.pack(fill="x", pady=(8, 0))
        ttk.Button(preflight, text="运行预检", command=self._preflight).pack(anchor="w")
        self.preflight_text = tk.Text(preflight, height=5, wrap="word", state="disabled", background="#f6f7f6")
        self.preflight_text.pack(fill="x", pady=(6, 0))
        actions = ttk.Frame(right)
        actions.pack(fill="x", pady=8)
        ttk.Button(actions, text="启动离线仿真", command=self._start_simulation).pack(side="left", fill="x", expand=True)
        ttk.Button(actions, text="停止仿真", command=self.engine.stop).pack(side="left", padx=(6, 0))

        health = ttk.LabelFrame(right, text="仿真健康状态与故障注入", padding=9)
        health.pack(fill="x")
        self.health_vars: dict[str, tk.BooleanVar] = {}
        toggles = [
            ("localization", "定位正常"),
            ("sensors", "传感器正常"),
            ("controller", "控制反馈正常"),
            ("runtime_link", "运行依赖正常"),
            ("observation_link", "观测链路正常"),
            ("emergency_stop", "急停触发"),
            ("obstacle", "前方障碍"),
        ]
        for index, (key, label) in enumerate(toggles):
            variable = tk.BooleanVar(value=key != "emergency_stop" and key != "obstacle")
            self.health_vars[key] = variable
            ttk.Checkbutton(health, text=label, variable=variable, command=self._health_update).grid(
                row=index // 2, column=index % 2, sticky="w", padx=(0, 8), pady=2
            )
        ttk.Label(health, text="模拟电量 %").grid(row=4, column=0, sticky="w")
        self.battery_var = tk.DoubleVar(value=100)
        ttk.Scale(health, from_=0, to=100, variable=self.battery_var, command=lambda _v: self._health_update()).grid(
            row=4, column=1, sticky="ew"
        )
        self.battery_label = ttk.Label(health, text="100%")
        self.battery_label.grid(row=5, column=1, sticky="e")
        health.columnconfigure(1, weight=1)

        status = ttk.LabelFrame(right, text="执行状态与记录", padding=9)
        status.pack(fill="both", expand=True, pady=(8, 0))
        self.state_label = ttk.Label(status, text="待执行", style="Section.TLabel")
        self.state_label.pack(anchor="w")
        self.status_text = tk.Text(status, height=8, wrap="word", state="disabled")
        self.status_text.pack(fill="both", expand=True, pady=(5, 0))
        ttk.Label(right, text="所有运行记录位于 data/runs；均为软件仿真证据。", foreground="#5b6562").pack(anchor="w", pady=(6, 0))

    def _bind_task_map(self) -> None:
        self.task.map_id = self.map_doc.map_id
        self.task.map_version = self.map_doc.version
        self._update_version_label()

    def _update_version_label(self) -> None:
        self.version_label.configure(text=f"任务 v{self.task.version} 绑定地图 v{self.task.map_version} · {self.task.map_id[:8]}")

    def _new_map(self) -> None:
        self.map_doc = MapDocument(name="新地图")
        self.map_name.set(self.map_doc.name)
        self.task = TaskDocument(name=self.task_name.get() or "巡检任务")
        self._bind_task_map()
        self._draw_map()
        self._log("已创建离线仿真空白地图；这不代表采集了真实环境地图。")

    def _save_map(self) -> None:
        self.map_doc.name = self.map_name.get().strip()
        try:
            path = save_map(self.map_doc)
        except (ValueError, OSError) as error:
            messagebox.showerror("地图未保存", str(error))
            return
        self._bind_task_map()
        self._log(f"地图已校验并保存：{path.name}")

    def _load_map_dialog(self) -> None:
        path = filedialog.askopenfilename(initialdir=MAP_DIR, filetypes=[("地图 JSON", "*.json")])
        if not path:
            return
        try:
            self.map_doc = load_map(Path(path))
        except (ValueError, OSError, KeyError, TypeError) as error:
            messagebox.showerror("地图加载失败", str(error))
            return
        self.map_name.set(self.map_doc.name)
        self._bind_task_map()
        self._draw_map()
        self._log(f"已加载并验证地图：{Path(path).name}")

    def _grid_geometry(self) -> tuple[float, float, float, float]:
        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        cell = min((width - 36) / self.map_doc.width, (height - 36) / self.map_doc.height)
        cell = max(8, cell)
        ox = (width - cell * self.map_doc.width) / 2
        oy = (height - cell * self.map_doc.height) / 2
        return cell, ox, oy, height

    def _point_pixel(self, point: Waypoint) -> tuple[float, float]:
        cell, ox, oy, _ = self._grid_geometry()
        return ox + (point.x + 0.5) * cell, oy + (point.y + 0.5) * cell

    def _draw_map(self) -> None:
        if not hasattr(self, "canvas"):
            return
        self.canvas.delete("all")
        cell, ox, oy, _ = self._grid_geometry()
        for x in range(self.map_doc.width + 1):
            px = ox + x * cell
            self.canvas.create_line(px, oy, px, oy + self.map_doc.height * cell, fill="#dce3e0")
        for y in range(self.map_doc.height + 1):
            py = oy + y * cell
            self.canvas.create_line(ox, py, ox + self.map_doc.width * cell, py, fill="#dce3e0")
        self.canvas.create_text(ox, oy - 12, text="空白仿真网格 · 非 SLAM 建图结果", anchor="w", fill="#66716d")
        route = [self._point_pixel(point) for point in self.task.waypoints]
        if self.task.return_point:
            route.append(self._point_pixel(self.task.return_point))
        if len(route) > 1:
            self.canvas.create_line(*[coordinate for point in route for coordinate in point], fill="#7185a5", width=2, dash=(5, 3))
        for index, point in enumerate(self.task.waypoints, start=1):
            self._draw_point(point, f"{index}", "#267c66", ("waypoint", index - 1))
        if self.task.return_point:
            self._draw_point(self.task.return_point, "返", "#cb6b31", ("return", 0))
        self._update_version_label()

    def _draw_point(self, point: Waypoint, label: str, color: str, key: tuple[str, int]) -> None:
        x, y = self._point_pixel(point)
        radius = 11
        selected = self.selected == key
        self.canvas.create_oval(x - radius, y - radius, x + radius, y + radius, fill=color, outline="#17211e" if selected else "white", width=3 if selected else 1)
        self.canvas.create_text(x, y, text=label, fill="white", font=("Segoe UI", 8, "bold"))

    def _canvas_click(self, event) -> None:
        cell, ox, oy, _ = self._grid_geometry()
        x = int((event.x - ox) // cell)
        y = int((event.y - oy) // cell)
        if not (0 <= x < self.map_doc.width and 0 <= y < self.map_doc.height):
            return
        point = Waypoint(x, y)
        if self.mode.get() == "return":
            self.task.return_point = point
            self.selected = ("return", 0)
        else:
            self.task.waypoints.append(point)
            self.selected = ("waypoint", len(self.task.waypoints) - 1)
        self.task.version += 1
        self._draw_map()

    def _select_nearest(self, event) -> None:
        candidates = [("waypoint", i, point) for i, point in enumerate(self.task.waypoints)]
        if self.task.return_point:
            candidates.append(("return", 0, self.task.return_point))
        if not candidates:
            return
        point = min(candidates, key=lambda item: (self._point_pixel(item[2])[0] - event.x) ** 2 + (self._point_pixel(item[2])[1] - event.y) ** 2)
        self.selected = (point[0], point[1])
        self._draw_map()

    def _delete_selected(self) -> None:
        if not self.selected:
            return
        kind, index = self.selected
        if kind == "waypoint" and index < len(self.task.waypoints):
            self.task.waypoints.pop(index)
        elif kind == "return":
            self.task.return_point = None
        self.task.version += 1
        self.selected = None
        self._draw_map()

    def _apply_config(self) -> None:
        converted: dict[str, float | int | None] = {}
        try:
            for key, variable in self.config_vars.items():
                raw = variable.get().strip()
                converted[key] = None if not raw else (float(raw) if "percent" in key else int(raw))
        except ValueError:
            messagebox.showerror("策略无效", "请为每个策略字段填写有效数字，或留空表示未配置。")
            return
        self.task.safety = SafetyConfig(**converted)
        self.task.version += 1
        errors = self.task.safety.validate()
        self._log("策略已更新。" + ("当前仍有未配置/无效项，启动将被拒绝。" if errors else "该值尚未获得现场验证，仍仅可用于仿真。"))

    def _save_task(self) -> None:
        self.task.name = self.task_name.get().strip() or "巡检任务"
        self._bind_task_map()
        try:
            path = save_task(self.task)
        except (ValueError, OSError) as error:
            messagebox.showerror("任务未保存", str(error))
            return
        self._log(f"任务已保存：{path.name}")

    def _load_task_dialog(self) -> None:
        path = filedialog.askopenfilename(initialdir=TASK_DIR, filetypes=[("任务 JSON", "*.json")])
        if not path:
            return
        try:
            self.task = load_task(Path(path))
        except (ValueError, OSError, KeyError, TypeError) as error:
            messagebox.showerror("任务加载失败", str(error))
            return
        self.task_name.set(self.task.name)
        for key, variable in self.config_vars.items():
            value = getattr(self.task.safety, key)
            variable.set("" if value is None else str(value))
        self.selected = None
        self._draw_map()
        self._log(f"已加载任务；地图版本绑定状态：{'匹配' if self.task.map_id == self.map_doc.map_id and self.task.map_version == self.map_doc.version else '不匹配'}")

    def _preflight(self) -> list[str]:
        self.task.name = self.task_name.get().strip() or "巡检任务"
        self.map_doc.name = self.map_name.get().strip()
        errors = self.task.validate(self.map_doc)
        health = self.simulator.health
        start_threshold = self.task.safety.battery_start_min_percent
        if start_threshold is None or health.battery_percent < start_threshold:
            errors.append(f"当前模拟电量 {health.battery_percent:.0f}% 低于启动门槛")
        if not all((health.localization, health.sensors, health.controller, health.runtime_link, health.observation_link)):
            errors.append("当前仿真健康状态存在未通过项")
        if health.emergency_stop:
            errors.append("仿真急停已触发")
        self.preflight_text.configure(state="normal")
        self.preflight_text.delete("1.0", "end")
        self.preflight_text.insert("1.0", "通过：仅表示软件仿真预检。" if not errors else "\n".join(f"• {error}" for error in errors))
        self.preflight_text.configure(state="disabled")
        self._log("预检通过（软件仿真）" if not errors else f"预检未通过：{len(errors)} 项")
        return errors

    def _start_simulation(self) -> None:
        if self.engine.state in ("巡航中", "返航中"):
            messagebox.showinfo("仿真运行中", "当前有仿真任务正在运行。")
            return
        errors = self._preflight()
        if errors:
            return
        if not messagebox.askyesno("启动离线仿真", "启动软件仿真？此操作不会连接或控制真实 Go2。"):
            return
        self.engine.start(self.task, self.root)

    def _health_update(self) -> None:
        for key, variable in self.health_vars.items():
            setattr(self.simulator.health, key, variable.get())
        self.simulator.health.battery_percent = self.battery_var.get()
        self.battery_label.configure(text=f"{self.battery_var.get():.0f}%")

    def _engine_update(self, state: str, detail: str) -> None:
        self.state_label.configure(text=state)
        self._log(f"[{state}] {detail}")

    def _log(self, text: str) -> None:
        if not hasattr(self, "status_text"):
            return
        self.status_text.configure(state="normal")
        self.status_text.insert("end", text + "\n")
        self.status_text.see("end")
        self.status_text.configure(state="disabled")
