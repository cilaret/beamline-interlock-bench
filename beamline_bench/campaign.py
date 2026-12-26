"""Run a reproducible virtual-clock fault campaign; exit nonzero on any failure."""

import argparse
import csv
import json
import platform
from dataclasses import asdict, dataclass
from pathlib import Path

from beamline_bench.core import Actuator, Command, Controller
from beamline_bench.simulation import Fault, Sensor


@dataclass(frozen=True)
class Case:
    name: str
    fault: Fault
    expected_state: str
    expected_cause: str
    budget_ms: int
    controller_stopped: bool = False


CASES = (
    Case("lost_signal", Fault.LOST_SIGNAL, "TRIPPED", "signal_timeout", 100),
    Case("stuck_value", Fault.STUCK_VALUE, "TRIPPED", "proof_stuck", 120),
    Case("out_of_range", Fault.OUT_OF_RANGE, "TRIPPED", "temperature_range", 10),
    Case("sensor_power_loss", Fault.POWER_LOSS, "POWER_OFF", "power_loss", 10),
    Case("controller_power_loss", Fault.NONE, "UNAVAILABLE", "permit_timeout", 100, True),
    Case("guard_open", Fault.GUARD_OPEN, "TRIPPED", "guard_open", 10),
    Case("cooling_loss", Fault.COOLING_LOSS, "TRIPPED", "cooling_loss", 10),
    Case("repeated_sequence", Fault.REPEATED_SEQUENCE, "TRIPPED", "signal_timeout", 100),
)


def run_case(case: Case, injection_ms: int = 300) -> dict:
    controller, sensor, actuator = Controller(), Sensor(), Actuator()
    response_ms = None
    controller_response_ms = None
    beam_was_on = False
    remained_off = True
    observed_state = "UNOBSERVED"
    observed_causes = ()
    trace = []
    status = controller.step(0)
    for now_ms in range(0, injection_ms + 401, 10):
        if now_ms == injection_ms:
            sensor.set_fault(case.fault)
        reading = sensor.sample(now_ms) if now_ms % 20 == 0 else None
        stopped = case.controller_stopped and now_ms >= injection_ms
        if not stopped:
            command = Command.ENABLE if now_ms == 200 else None
            status = controller.step(now_ms, reading, command)
            beam_enabled = actuator.step(now_ms, now_ms, status.permit)
        else:
            beam_enabled = actuator.step(now_ms)
        if now_ms == injection_ms - 10:
            beam_was_on = beam_enabled
        if now_ms >= injection_ms:
            if controller_response_ms is None and not stopped and not status.permit:
                controller_response_ms = now_ms - injection_ms
            if not beam_enabled and response_ms is None:
                response_ms = now_ms - injection_ms
                observed_state = "UNAVAILABLE" if stopped else status.state.value
                observed_causes = ("permit_timeout",) if stopped else status.causes
            if response_ms is not None and beam_enabled:
                remained_off = False
        trace.append(
            {
                "time_ms": now_ms,
                "state": "UNAVAILABLE" if stopped else status.state.value,
                "permit": None if stopped else status.permit,
                "beam_enabled": beam_enabled,
                "causes": list(status.causes) if not stopped else [],
            }
        )
    passed = (
        beam_was_on
        and remained_off
        and response_ms is not None
        and response_ms <= case.budget_ms
        and observed_state == case.expected_state
        and case.expected_cause in observed_causes
    )
    return {
        "case": case.name,
        "expected_state": case.expected_state,
        "actual_state": observed_state,
        "expected_cause": case.expected_cause,
        "actual_causes": list(observed_causes),
        "expected_beam_enabled": False,
        "actual_beam_enabled": trace[-1]["beam_enabled"],
        "budget_ms": case.budget_ms,
        "controller_response_ms": controller_response_ms,
        "actuator_response_ms": response_ms,
        "beam_was_on": beam_was_on,
        "remained_off": remained_off,
        "passed": passed,
        "trace": trace,
    }


def write_results(results: list[dict], output: Path, metadata: dict):
    output.mkdir(parents=True, exist_ok=True)
    (output / "campaign.json").write_text(
        json.dumps({"metadata": metadata, "results": results}, indent=2, allow_nan=False) + "\n"
    )
    fields = list(dict.fromkeys(name for row in results for name in row if name != "trace"))
    with (output / "campaign.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows({key: row.get(key) for key in fields} for row in results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("artifacts/model"))
    args = parser.parse_args()
    results = [run_case(case) for case in CASES]
    write_results(
        results,
        args.output,
        {
            "mode": "deterministic_virtual_clock",
            "python": platform.python_version(),
            "tick_ms": 10,
            "sensor_period_ms": 20,
            "injection_ms": 300,
            "settings": asdict(Controller().settings),
            "timing_note": "Simulated elapsed milliseconds, not wall-clock or hardware latency.",
        },
    )
    for row in results:
        print(
            f"{'PASS' if row['passed'] else 'FAIL'} {row['case']}: "
            f"{row['actual_state']}, actuator {row['actuator_response_ms']} ms "
            f"(budget {row['budget_ms']} ms)"
        )
    print(f"Results: {args.output}")
    return 0 if all(row["passed"] for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
