import unittest
from unittest.mock import patch

from go2_mvp.adapters import OfflineSimulator
from go2_mvp.engine import PatrolEngine
from go2_mvp.models import SafetyConfig, TaskDocument, Waypoint


class FakeRoot:
    def __init__(self):
        self.pending = []
        self.next_id = 0

    def after(self, _delay, callback):
        self.next_id += 1
        self.pending.append((self.next_id, callback))
        return self.next_id

    def after_cancel(self, timer_id):
        self.pending = [item for item in self.pending if item[0] != timer_id]

    def run_next(self):
        _timer_id, callback = self.pending.pop(0)
        callback()


class PatrolEngineTests(unittest.TestCase):
    def test_low_battery_transition_does_not_complete_return_in_same_step(self):
        simulator = OfflineSimulator()
        simulator.health.battery_percent = 30
        root = FakeRoot()
        updates = []
        engine = PatrolEngine(simulator, lambda state, detail: updates.append((state, detail)))
        task = TaskDocument(
            waypoints=[Waypoint(1, 1)],
            return_point=Waypoint(0, 0),
            safety=SafetyConfig(
                battery_start_min_percent=50,
                battery_return_percent=40,
                battery_min_return_reserve_percent=10,
                obstacle_wait_seconds=5,
                obstacle_replan_limit=2,
                obstacle_replan_seconds=20,
            ),
        )

        with patch("go2_mvp.engine.append_run_event"):
            engine.start(task, root)
            root.run_next()

            self.assertEqual(engine.state, "返航中")
            self.assertFalse(any(detail.startswith("仿真到达返航点") for _, detail in updates))
            self.assertEqual(len(root.pending), 1)

            root.run_next()

        self.assertEqual(engine.state, "已完成")
        self.assertTrue(any(detail.startswith("仿真到达返航点") for _, detail in updates))


if __name__ == "__main__":
    unittest.main()
