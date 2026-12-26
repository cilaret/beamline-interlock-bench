"""Real DDS fault campaign with separate sensor, controller, and actuator processes."""

import json
import os
import platform
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

try:
    import rclpy
    from std_msgs.msg import String

    from beamline_bench.ros_nodes import bench_qos, control_qos, monotonic_ms
except ImportError:
    rclpy = None

from beamline_bench.campaign import CASES, write_results


@unittest.skipIf(rclpy is None, "requires a sourced ROS 2 installation")
class RosCampaignTests(unittest.TestCase):
    def setUp(self):
        rclpy.init()
        self.node = rclpy.create_node("campaign_observer")
        self.processes = []
        self.log_handles = []
        self.entities = []
        self.output = Path(os.environ.get("BENCH_ROS_OUTPUT", "artifacts/ros"))
        self.output.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.stop_processes()
        self.node.destroy_node()
        rclpy.shutdown()

    def stop_processes(self):
        for process in self.processes:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
        for process in self.processes:
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        self.processes.clear()
        for handle in self.log_handles:
            handle.close()
        self.log_handles.clear()
        for kind, entity in self.entities:
            getattr(self.node, f"destroy_{kind}")(entity)
        self.entities.clear()

    def wait_for(self, predicate, timeout=5.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            rclpy.spin_once(self.node, timeout_sec=0.01)
            if predicate():
                return
            failed = [
                process.returncode for process in self.processes if process.poll() is not None
            ]
            if failed and not self.allow_stopped_controller:
                self.fail(f"ROS process exited unexpectedly: {failed}; see {self.output}")
        recent = self.statuses[-3:] if hasattr(self, "statuses") else []
        self.fail(f"Timed out; recent controller statuses: {recent}; logs: {self.output}")

    def spin_for(self, duration):
        deadline = time.monotonic() + duration
        while time.monotonic() < deadline:
            rclpy.spin_once(self.node, timeout_sec=0.01)

    def create_case(self, case):
        namespace = f"/campaign_{os.getpid()}_{case.name}"
        self.statuses, self.actuator_states, self.acknowledgements = [], [], []
        self.allow_stopped_controller = False
        for topic, destination in (
            ("status", self.statuses),
            ("actuator", self.actuator_states),
            ("fault_state", self.acknowledgements),
        ):
            subscription = self.node.create_subscription(
                String,
                f"{namespace}/{topic}",
                lambda incoming, sink=destination: sink.append(json.loads(incoming.data)),
                control_qos() if topic == "fault_state" else bench_qos(),
            )
            self.entities.append(("subscription", subscription))
        self.command = self.node.create_publisher(String, f"{namespace}/command", control_qos())
        self.fault = self.node.create_publisher(String, f"{namespace}/fault", control_qos())
        self.entities.extend([("publisher", self.command), ("publisher", self.fault)])
        for role in ("sensor", "interlock", "actuator"):
            log = (self.output / f"{case.name}-{role}.log").open("w")
            self.log_handles.append(log)
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "beamline_bench.ros_nodes",
                    role,
                    "--ros-args",
                    "-r",
                    f"__ns:={namespace}",
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            self.processes.append(process)
        self.wait_for(
            lambda: (
                self.command.get_subscription_count() == 1
                and self.fault.get_subscription_count() == 1
                and bool(self.statuses)
                and not self.statuses[-1]["causes"]
                and bool(self.actuator_states)
            )
        )
        self.assertFalse(self.actuator_states[-1]["beam_enabled"])
        self.spin_for(0.2)
        self.command.publish(String(data="reset"))
        self.wait_for(lambda: self.statuses[-1]["state"] == "READY")
        self.command.publish(String(data="enable"))
        self.wait_for(lambda: self.actuator_states[-1]["beam_enabled"])
        self.spin_for(0.1)
        self.assertTrue(self.actuator_states[-1]["beam_enabled"])

    def run_fault(self, case):
        self.create_case(case)
        if case.controller_stopped:
            self.allow_stopped_controller = True
            injection_ms = monotonic_ms()
            self.processes[1].kill()
            self.processes[1].wait(timeout=3)
        else:
            self.fault.publish(String(data=case.fault.value))
            self.wait_for(lambda: bool(self.acknowledgements))
            injection_ms = self.acknowledgements[-1]["time_ms"]

        def off_samples():
            return [
                row
                for row in self.actuator_states
                if row["time_ms"] >= injection_ms and not row["beam_enabled"]
            ]

        self.wait_for(lambda: bool(off_samples()))
        first_off_index = next(
            index
            for index, row in enumerate(self.actuator_states)
            if row["time_ms"] >= injection_ms and not row["beam_enabled"]
        )
        first_off = self.actuator_states[first_off_index]["time_ms"]
        self.spin_for(0.2)
        post_trip = self.actuator_states[first_off_index:]
        remained_off = all(not row["beam_enabled"] for row in post_trip)
        if case.controller_stopped:
            observed_state, controller_response_ms = "UNAVAILABLE", None
            causes = (
                ["permit_timeout"]
                if self.actuator_states[first_off_index]["requires_rearm"]
                else ["unexpected_disable"]
            )
        else:
            self.wait_for(
                lambda: any(
                    row["time_ms"] >= injection_ms and row["state"] == case.expected_state
                    for row in self.statuses
                )
            )
            tripped = [
                row for row in self.statuses if row["time_ms"] >= injection_ms and not row["permit"]
            ]
            first_trip = min(tripped, key=lambda row: row["time_ms"])
            observed_state, causes = first_trip["state"], first_trip["causes"]
            controller_response_ms = first_trip["time_ms"] - injection_ms
        response_ms = first_off - injection_ms
        budget_ms = 500
        result = {
            "case": case.name,
            "expected_state": case.expected_state,
            "actual_state": observed_state,
            "expected_cause": case.expected_cause,
            "actual_causes": causes,
            "expected_beam_enabled": False,
            "actual_beam_enabled": self.actuator_states[-1]["beam_enabled"],
            "budget_ms": budget_ms,
            "controller_response_ms": controller_response_ms,
            "actuator_response_ms": response_ms,
            "beam_was_on": True,
            "remained_off": remained_off,
            "passed": (
                remained_off
                and 0 <= response_ms <= budget_ms
                and observed_state == case.expected_state
                and case.expected_cause in causes
            ),
            "trace": {
                "fault_time_ms": injection_ms,
                "controller": list(self.statuses),
                "actuator": list(self.actuator_states),
            },
        }
        if not case.controller_stopped:
            self.fault.publish(String(data="none"))
            self.wait_for(lambda: self.acknowledgements[-1]["fault"] == "none")
            self.spin_for(0.25)
            self.assertFalse(self.actuator_states[-1]["beam_enabled"])
            self.assertEqual(self.statuses[-1]["state"], "TRIPPED")
            self.command.publish(String(data="reset"))
            self.wait_for(lambda: self.statuses[-1]["state"] == "READY")
            self.assertFalse(self.actuator_states[-1]["beam_enabled"])
            self.command.publish(String(data="enable"))
            self.wait_for(lambda: self.actuator_states[-1]["beam_enabled"])
        return result

    def test_fault_campaign(self):
        results = []
        for case in CASES:
            with self.subTest(case=case.name):
                try:
                    result = self.run_fault(case)
                    results.append(result)
                    print(f"{case.name}: {result['actuator_response_ms']} ms", flush=True)
                    self.assertTrue(
                        result["passed"],
                        {key: value for key, value in result.items() if key != "trace"},
                    )
                except Exception as error:
                    if not results or results[-1]["case"] != case.name:
                        results.append(
                            {
                                "case": case.name,
                                "expected_state": case.expected_state,
                                "actual_state": "UNOBSERVED",
                                "expected_cause": case.expected_cause,
                                "actual_causes": [],
                                "expected_beam_enabled": False,
                                "actual_beam_enabled": None,
                                "budget_ms": 500,
                                "controller_response_ms": None,
                                "actuator_response_ms": None,
                                "beam_was_on": False,
                                "remained_off": False,
                                "passed": False,
                                "error": str(error),
                                "trace": {},
                            }
                        )
                    else:
                        results[-1]["passed"] = False
                        results[-1]["error"] = str(error)
                    raise
                finally:
                    self.stop_processes()
        write_results(
            results,
            self.output,
            {
                "mode": "ROS_2_separate_processes_same_host_monotonic_clock",
                "ros_distro": os.environ.get("ROS_DISTRO", "unknown"),
                "rmw": os.environ.get("RMW_IMPLEMENTATION", "distribution_default"),
                "python": platform.python_version(),
                "platform": platform.platform(),
                "timing_note": (
                    "Observed software timing; 500 ms bench acceptance, no hard-real-time claim."
                ),
            },
        )
        self.assertEqual(len(results), len(CASES))


if __name__ == "__main__":
    unittest.main()
