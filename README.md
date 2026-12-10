# Go2 EDU 建图与巡检

Windows 桌面离线仿真 MVP，用于编辑栅格地图与巡检任务、运行预检并检查巡航和返航状态机。

## 运行

需要 Windows 10/11、Python 3.10 或更高版本，并包含 Tkinter：

```powershell
python main.py
```

## 构建 Windows EXE

```powershell
python -m pip install -r requirements-build.txt
.\build.ps1
```

构建产物位于 `dist/Go2EduPatrol.exe`。完整运行说明见 [docs/RUNNING.md](docs/RUNNING.md)。

## 当前边界

- 程序只使用离线仿真器，不连接、扫描或控制真实 Go2。
- 地图是软件内的空白栅格，不是传感器采集或 SLAM 建图结果。
- 真实建图、定位、巡航、返航与拔线后的行为尚未完成现场验证。
