"""Permit sequencing and an independently evaluated actuator lease."""

import math
from dataclasses import dataclass
from enum import Enum


class State(str, Enum):
    SAFE = "SAFE"
    READY = "READY"
    BEAM_ON = "BEAM_ON"
    INHIBITED = "INHIBITED"
    TRIPPED = "TRIPPED"
    POWER_OFF = "POWER_OFF"


class Command(str, Enum):
    ENABLE = "enable"
    DISABLE = "disable"
    INHIBIT = "inhibit"
    CLEAR_INHIBIT = "clear_inhibit"
    RESET = "reset"


@dataclass(frozen=True)
class Settings:
    signal_timeout_ms: int = 100
    proof_timeout_ms: int = 120
    healthy_dwell_ms: int = 100
    actuator_timeout_ms: int = 100
    minimum_temperature_c: float = 10.0
    maximum_temperature_c: float = 60.0

    def __post_init__(self):
        for timeout in (
            self.signal_timeout_ms,
            self.proof_timeout_ms,
            self.healthy_dwell_ms,
            self.actuator_timeout_ms,
        ):
            if type(timeout) is not int or timeout <= 0:
                raise ValueError("timeouts must be positive integer milliseconds")
        if not (
            math.isfinite(self.minimum_temperature_c)
            and math.isfinite(self.maximum_temperature_c)
            and self.minimum_temperature_c < self.maximum_temperature_c
        ):
            raise ValueError("temperature bounds must be finite and increasing")


@dataclass(frozen=True)
class Sample:
    sequence: int
    temperature_c: float
    guard_closed: bool
    cooling_ok: bool
    power_ok: bool
    proof_bit: bool

    def __post_init__(self):
        if type(self.sequence) is not int or self.sequence < 0:
            raise ValueError("sequence must be a nonnegative integer")
        if type(self.temperature_c) not in (int, float):
            raise ValueError("temperature must be numeric")
        for value in (self.guard_closed, self.cooling_ok, self.power_ok, self.proof_bit):
            if type(value) is not bool:
                raise ValueError("digital channels must be booleans")


@dataclass(frozen=True)
class Status:
    state: State
    permit: bool
    causes: tuple[str, ...]
    latched_causes: tuple[str, ...]
    command_accepted: bool | None = None


class Controller:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()
        self.state = State.SAFE
        self.sample: Sample | None = None
        self.last_received_ms: int | None = None
        self.last_proof_change_ms: int | None = None
        self.proof_exercised = False
        self.healthy_since_ms: int | None = None
        self.last_step_ms: int | None = None
        self.latched_causes: set[str] = set()
        self.inhibited = False
        self.beam_requested = False
        self.invalid_input = False

    def step(
        self,
        now_ms: int,
        sample: Sample | None = None,
        command: Command | None = None,
        invalid_input: bool = False,
    ) -> Status:
        if type(now_ms) is not int or now_ms < 0:
            raise ValueError("time must be nonnegative integer milliseconds")
        if self.last_step_ms is not None and now_ms < self.last_step_ms:
            raise ValueError("monotonic time moved backwards")
        if command is not None and not isinstance(command, Command):
            raise ValueError("unknown command")
        evaluation_gap = (
            self.last_step_ms is not None
            and now_ms - self.last_step_ms >= self.settings.signal_timeout_ms
        )
        self.last_step_ms = now_ms
        if invalid_input:
            self.invalid_input = True
        if sample is not None and (self.sample is None or sample.sequence > self.sample.sequence):
            if self.sample is None or sample.proof_bit != self.sample.proof_bit:
                self.last_proof_change_ms = now_ms
                if self.sample is not None:
                    self.proof_exercised = True
            self.sample = sample
            self.last_received_ms = now_ms
            self.invalid_input = False

        causes = self._causes(now_ms)
        if evaluation_gap:
            causes.add("controller_gap")
        if causes:
            self.healthy_since_ms = None
            self.beam_requested = False
            if self.sample is not None or self.invalid_input:
                self.latched_causes.update(causes)
        elif self.healthy_since_ms is None:
            self.healthy_since_ms = now_ms
        settled = (
            self.healthy_since_ms is not None
            and now_ms - self.healthy_since_ms >= self.settings.healthy_dwell_ms
            and self.proof_exercised
        )

        accepted = None
        if command is not None:
            accepted = False
            if command is Command.DISABLE:
                self.beam_requested = False
                accepted = True
            elif command is Command.INHIBIT:
                self.inhibited = True
                self.beam_requested = False
                accepted = True
            elif command is Command.CLEAR_INHIBIT:
                self.inhibited = False
                accepted = True
            elif command is Command.RESET and not causes and settled:
                self.latched_causes.clear()
                self.beam_requested = False
                accepted = True
            elif (
                command is Command.ENABLE
                and not causes
                and settled
                and not self.latched_causes
                and not self.inhibited
            ):
                self.beam_requested = True
                accepted = True

        if self.sample is not None and not self.sample.power_ok:
            self.state = State.POWER_OFF
        elif self.latched_causes:
            self.state = State.TRIPPED
        elif self.inhibited:
            self.state = State.INHIBITED
        elif causes or not settled:
            self.state = State.SAFE
        elif self.beam_requested:
            self.state = State.BEAM_ON
        else:
            self.state = State.READY
        return Status(
            self.state,
            self.state is State.BEAM_ON,
            tuple(sorted(causes)),
            tuple(sorted(self.latched_causes)),
            accepted,
        )

    def _causes(self, now_ms: int) -> set[str]:
        causes = set()
        if self.invalid_input:
            causes.add("invalid_input")
        if self.sample is None:
            causes.add("no_signal")
            return causes
        if now_ms - self.last_received_ms >= self.settings.signal_timeout_ms:
            causes.add("signal_timeout")
        if now_ms - self.last_proof_change_ms >= self.settings.proof_timeout_ms:
            causes.add("proof_stuck")
        if not self.sample.power_ok:
            causes.add("power_loss")
        if not self.sample.guard_closed:
            causes.add("guard_open")
        if not self.sample.cooling_ok:
            causes.add("cooling_loss")
        if not (
            self.settings.minimum_temperature_c
            <= self.sample.temperature_c
            <= self.settings.maximum_temperature_c
            and math.isfinite(self.sample.temperature_c)
        ):
            causes.add("temperature_range")
        return causes


class Actuator:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()
        self.last_sequence = -1
        self.last_received_ms: int | None = None
        self.last_step_ms: int | None = None
        self.beam_enabled = False
        self.requires_rearm = True

    def step(
        self,
        now_ms: int,
        sequence: int | None = None,
        permit: bool = False,
        invalid_input: bool = False,
    ) -> bool:
        if type(now_ms) is not int or now_ms < 0:
            raise ValueError("time must be nonnegative integer milliseconds")
        if self.last_step_ms is not None and now_ms < self.last_step_ms:
            raise ValueError("monotonic time moved backwards")
        self.last_step_ms = now_ms
        if sequence is not None:
            if type(sequence) is not int or sequence < 0 or type(permit) is not bool:
                invalid_input = True
            elif sequence > self.last_sequence:
                self.last_sequence = sequence
                self.last_received_ms = now_ms
                if not permit:
                    self.requires_rearm = False
                self.beam_enabled = permit and not self.requires_rearm
            elif not permit:
                self.beam_enabled = False
        if invalid_input:
            self.beam_enabled = False
            self.requires_rearm = True
        if (
            self.last_received_ms is None
            or now_ms - self.last_received_ms >= self.settings.actuator_timeout_ms
        ):
            self.beam_enabled = False
            self.requires_rearm = True
        return self.beam_enabled
