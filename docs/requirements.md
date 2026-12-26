# Requirements and verification

## Scope and basis

The equipment under study is an abstract beam-enable output. A simulated temperature, cooling status, guard status, power diagnostic, and exercised proof bit form its input set. No beam energy, real device, wiring, radiation shielding, personnel-access procedure, or proprietary design is represented.

The public IEC functional-safety overview motivates stating requirements and verifying behavior throughout a lifecycle. Public accelerator literature motivates combining equipment permissions and withdrawing beam authorization on faults. These sources do **not** specify this bench's numeric values, state names, diagnostic implementation, or acceptance limits. See [sources and attribution](sources.md). No IEC 61508 compliance or safety integrity level is claimed.

## Bench assumptions

1. One sensor publisher and one interlock publisher operate in an isolated ROS namespace. All processes share a host. DDS publishers are trusted; the bench is not a secure control protocol.
2. A valid sample has a strictly advancing acquisition sequence. Replayed or reordered frames do not refresh freshness. A restarted publisher must be restarted with the whole bench; session negotiation is out of scope.
3. Temperature in the closed interval 10–60 °C is permitted. Normal temperature is 25 °C. These are illustrative values.
4. The diagnostic proof bit toggles every 40 ms. It is a deliberately exercised simulated signal. Freezing it models a stuck **diagnostic path**, even while acquisition sequence numbers advance. A constant legitimate temperature is allowed; an in-range sensor frozen at a believable value cannot be diagnosed from that value alone.
5. Sensors publish every 20 ms; controller and actuator timers run every 10 ms. Signal freshness expires at age ≥100 ms. A diagnostic bit unchanged for ≥120 ms is faulty. Arming/reset requires ≥100 ms of continuously healthy inputs and at least one observed proof transition.
6. The actuator expires an unrenewed permit after ≥100 ms, defaults off, and cannot restart from a returning enable alone. It must receive a new advancing disable before an advancing enable. The actuator itself remains powered during the controller-loss experiment.
7. All timers and age checks use local monotonic time. Simulation uses integer virtual milliseconds; ROS uses a steady timer and `time.monotonic_ns()` converted to milliseconds. ROS `/clock` cannot suspend these checks.

## Small hazard review

| Undesired behavior | Bench mechanism | Residual limitation |
| --- | --- | --- |
| Beam enabled with an unhealthy input | Fault priority, range checks, trip latch | Common-mode software errors and real sensor coverage are unassessed |
| Old data sustains permission | Sequence checks, reception watchdog, shallow volatile DDS queues | Reception time does not establish end-to-end source age |
| Controller disappears while output is enabled | Independent actuator lease | A failed actuator/host cannot execute its software watchdog |
| Beam restarts after fault clearance or link return | Reset/enable sequence; actuator rearm latch | Stale advancing frames and hostile publishers are outside the trust model |
| Diagnostic is frozen while messages still arrive | Proof-change watchdog | Does not detect every possible stuck physical process reading |

## Requirements and acceptance

Test names below refer to `tests/test_core.py` unless another file is named. `RosCampaignTests.test_fault_campaign` in `ros_tests/test_ros_campaign.py` runs all eight cases as subtests and checks recovery for every surviving controller.

| ID | Requirement | Acceptance / verification |
| --- | --- | --- |
| R01 | Startup and controller restart shall have no beam permit. No early enable shall be remembered. | `test_startup_and_early_enable_do_not_queue_a_start`; `test_controller_restart_starts_without_permit` |
| R02 | Permit shall require healthy, fresh inputs, an exercised proof bit, the healthy dwell, no trip/inhibit, and an explicit enable. | `test_startup_requires_an_exercised_diagnostic`; startup/enable tests; all campaign preconditions |
| R03 | A signal gap ≥100 ms shall withdraw permit and latch `signal_timeout`. Duplicate/reordered frames shall not extend the age. | Exact boundary and out-of-order tests; `lost_signal` / `repeated_sequence` campaigns |
| R04 | A proof value unchanged ≥120 ms shall trip even with fresh acquisition sequences. | `test_stuck_diagnostic_with_fresh_sequence`; `stuck_value` campaigns |
| R05 | Temperature outside 10–60 °C, including NaN/∞, shall trip. Endpoints shall be accepted. | `test_numeric_bounds_and_nonfinite_values`; `out_of_range` campaigns |
| R06 | Reported input power loss shall force `POWER_OFF`; loss of controller execution shall remove simulated beam through the actuator watchdog. | `test_power_restoration_does_not_restart`; both power-loss campaign cases; lease boundary test |
| R07 | Faults shall outrank enable/reset. Cause history shall persist until an accepted reset. | `test_fault_has_priority_over_enable_and_reset`; `test_multiple_causes_are_retained_until_reset` |
| R08 | Restored inputs shall require the dwell and an accepted reset. Reset shall leave beam off; a separate enable is needed. | `test_recovery_requires_dwell_then_reset_then_new_enable`; live recovery checks |
| R09 | Inhibit and disable shall drop permit. Clearing inhibit shall not start beam. | `test_inhibit_clear_and_disable_require_new_enable` |
| R10 | Guard-open and cooling-loss shall trip. | `guard_open` / `cooling_loss` campaigns |
| R11 | Malformed sensor/permit frames shall fail closed. JSON strings shall not be coerced to booleans. | `tests/test_protocol.py`; malformed-input and invalid-actuator tests |
| R12 | A controller evaluation gap ≥100 ms shall latch a trip even when fresh input arrives on resumption. An actuator lease trip shall require a new disable before enabling. | Controller-stall and actuator-rearm tests |
| R13 | Every campaign shall record expected/actual behavior, cause, response time, budget, and pass/fail, and return nonzero on failure. | `CampaignTests.test_every_fault_at_multiple_injection_phases`; `tests/test_campaign.py` checks a failing expectation and partial-failure export; both runners; checked-in reference outputs |

## Timing acceptance

The deterministic campaign starts beam at 200 ms and injects faults at 300 ms. It samples on a 10 ms grid and updates sensors every 20 ms. Unit tests additionally vary injection from 300 to 370 ms in 10 ms increments: 8 cases × 8 phases = 64 trials. Direct injected faults have a 10 ms budget; signal/replay loss 100 ms; stuck proof 120 ms; missing controller output 100 ms. Immediate same-tick reactions can record 0 ms; that is simulation ordering, not zero physical latency.

The ROS campaign measures from the sensor's fault-application acknowledgement to the actuator's first disabled report. Controller loss starts immediately before the kill request. Both timestamps use the same host monotonic clock. The live acceptance limit is 500 ms for every case, allowing DDS and ordinary OS scheduling; it is a deliberately separate software integration criterion, not an extension or validation of the deterministic budgets. No probabilistic worst-case execution-time, availability, or physical stopping-time claim is made.
