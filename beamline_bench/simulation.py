"""Input generator shared by the deterministic campaign and ROS sensor node."""

from dataclasses import replace
from enum import Enum

from beamline_bench.core import Sample


class Fault(str, Enum):
    NONE = "none"
    LOST_SIGNAL = "lost_signal"
    STUCK_VALUE = "stuck_value"
    OUT_OF_RANGE = "out_of_range"
    POWER_LOSS = "power_loss"
    GUARD_OPEN = "guard_open"
    COOLING_LOSS = "cooling_loss"
    REPEATED_SEQUENCE = "repeated_sequence"


class Sensor:
    def __init__(self):
        self.sequence = 0
        self.fault = Fault.NONE
        self.frozen_sample: Sample | None = None
        self.last_sample: Sample | None = None

    def set_fault(self, fault: Fault):
        if fault != self.fault:
            self.frozen_sample = self.last_sample
        self.fault = fault

    def sample(self, now_ms: int) -> Sample | None:
        self.sequence += 1
        reading = Sample(self.sequence, 25.0, True, True, True, (now_ms // 40) % 2 == 1)
        if self.fault is Fault.LOST_SIGNAL:
            return None
        if self.fault is Fault.STUCK_VALUE:
            reading = replace(
                reading, proof_bit=self.frozen_sample.proof_bit if self.frozen_sample else False
            )
        elif self.fault is Fault.OUT_OF_RANGE:
            reading = replace(reading, temperature_c=80.0)
        elif self.fault is Fault.POWER_LOSS:
            reading = replace(reading, power_ok=False)
        elif self.fault is Fault.GUARD_OPEN:
            reading = replace(reading, guard_closed=False)
        elif self.fault is Fault.COOLING_LOSS:
            reading = replace(reading, cooling_ok=False)
        elif self.fault is Fault.REPEATED_SEQUENCE and self.frozen_sample is not None:
            reading = self.frozen_sample
        self.last_sample = reading
        return reading
