"""Three separate ROS 2 processes around the same tested simulation core."""

import json
import signal
import sys
import time
from dataclasses import asdict

import rclpy
from rclpy.clock import Clock, ClockType
from rclpy.duration import Duration
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, HistoryPolicy, QoSProfile, ReliabilityPolicy
from std_msgs.msg import String

from beamline_bench.core import Actuator, Command, Controller
from beamline_bench.protocol import decode_permit, decode_sample, encode_permit, encode_sample
from beamline_bench.simulation import Fault, Sensor


def monotonic_ms() -> int:
    return time.monotonic_ns() // 1_000_000


def bench_qos() -> QoSProfile:
    return QoSProfile(
        history=HistoryPolicy.KEEP_LAST,
        depth=1,
        reliability=ReliabilityPolicy.RELIABLE,
        durability=DurabilityPolicy.VOLATILE,
        lifespan=Duration(seconds=0.05),
    )


def control_qos() -> QoSProfile:
    return QoSProfile(
        depth=10,
        reliability=ReliabilityPolicy.RELIABLE,
        durability=DurabilityPolicy.VOLATILE,
    )


def message(value: dict) -> String:
    return String(data=json.dumps(value, allow_nan=False))


class SensorNode(Node):
    def __init__(self):
        super().__init__("sensor")
        self.sensor = Sensor()
        self.output = self.create_publisher(String, "sensors", bench_qos())
        self.fault_state = self.create_publisher(String, "fault_state", control_qos())
        self.create_subscription(String, "fault", self.on_fault, control_qos())
        self.create_timer(0.02, self.tick, clock=Clock(clock_type=ClockType.STEADY_TIME))

    def on_fault(self, incoming: String):
        try:
            fault = Fault(incoming.data)
        except ValueError:
            self.get_logger().warning("Ignored unknown fault name")
            return
        self.sensor.set_fault(fault)
        self.fault_state.publish(message({"fault": fault.value, "time_ms": monotonic_ms()}))

    def tick(self):
        sample = self.sensor.sample(monotonic_ms())
        if sample is not None:
            self.output.publish(String(data=encode_sample(sample)))


class InterlockNode(Node):
    def __init__(self):
        super().__init__("interlock")
        self.controller = Controller()
        self.sequence = 0
        self.permit_output = self.create_publisher(String, "permit", bench_qos())
        self.status_output = self.create_publisher(String, "status", bench_qos())
        self.create_subscription(String, "sensors", self.on_sample, bench_qos())
        self.create_subscription(String, "command", self.on_command, control_qos())
        self.create_timer(0.01, self.tick, clock=Clock(clock_type=ClockType.STEADY_TIME))

    def on_sample(self, incoming: String):
        now_ms = monotonic_ms()
        try:
            sample = decode_sample(incoming.data)
        except ValueError:
            status = self.controller.step(now_ms, invalid_input=True)
        else:
            status = self.controller.step(now_ms, sample=sample)
        self.publish(status, now_ms)

    def on_command(self, incoming: String):
        try:
            command = Command(incoming.data)
        except ValueError:
            self.get_logger().warning("Ignored unknown command")
            return
        now_ms = monotonic_ms()
        self.publish(self.controller.step(now_ms, command=command), now_ms)

    def tick(self):
        now_ms = monotonic_ms()
        self.publish(self.controller.step(now_ms), now_ms)

    def publish(self, status, now_ms: int):
        self.sequence += 1
        self.permit_output.publish(String(data=encode_permit(self.sequence, status.permit)))
        self.status_output.publish(message({**asdict(status), "time_ms": now_ms}))


class ActuatorNode(Node):
    def __init__(self):
        super().__init__("actuator")
        self.actuator = Actuator()
        self.output = self.create_publisher(String, "actuator", bench_qos())
        self.create_subscription(String, "permit", self.on_permit, bench_qos())
        self.create_timer(0.01, self.tick, clock=Clock(clock_type=ClockType.STEADY_TIME))

    def on_permit(self, incoming: String):
        now_ms = monotonic_ms()
        try:
            sequence, permit = decode_permit(incoming.data)
        except ValueError:
            enabled = self.actuator.step(now_ms, invalid_input=True)
        else:
            enabled = self.actuator.step(now_ms, sequence, permit)
        self.output.publish(
            message(
                {
                    "beam_enabled": enabled,
                    "time_ms": now_ms,
                    "requires_rearm": self.actuator.requires_rearm,
                }
            )
        )

    def tick(self):
        now_ms = monotonic_ms()
        enabled = self.actuator.step(now_ms)
        self.output.publish(
            message(
                {
                    "beam_enabled": enabled,
                    "time_ms": now_ms,
                    "requires_rearm": self.actuator.requires_rearm,
                }
            )
        )


def _spin(node_type, args=None):
    rclpy.init(args=args)
    node = node_type()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


def sensor_main(args=None):
    _spin(SensorNode, args)


def interlock_main(args=None):
    _spin(InterlockNode, args)


def actuator_main(args=None):
    _spin(ActuatorNode, args)


if __name__ == "__main__":
    entry_points = {"sensor": sensor_main, "interlock": interlock_main, "actuator": actuator_main}
    if len(sys.argv) < 2 or sys.argv[1] not in entry_points:
        raise SystemExit("usage: python -m beamline_bench.ros_nodes sensor|interlock|actuator")
    entry_points[sys.argv[1]](sys.argv[2:])
