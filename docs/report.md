# Short engineering report

**Generic beamline interlock and permit bench — 26 December 2026**

## Objective and scope

Build a software model that makes permit sequencing, fault withdrawal, and deliberate recovery observable and testable. The delivered repository contains a Python state machine, three ROS 2 node processes, fault injection, automated result records, and reproducible operating instructions. All design inputs are generic and public; [the source register](sources.md) distinguishes IEC/CERN-inspired principles from locally selected bench assumptions.

The output is a simulated beam-enable flag. There is no connection to accelerator equipment, no radiation/personnel protection function, and no claim of IEC 61508 compliance, SIL, physical shutdown performance, or hard-real-time operation.

## Implementation and method

The ROS-independent controller has six states and explicit enable, disable, inhibit, clear-inhibit, and reset commands. It grants a permit only after healthy inputs, an exercised diagnostic proof bit, and a 100 ms dwell. Faults outrank commands and latch their causes. Fault clearance does not restore the old beam request: reset leaves the beam off, then a separate enable is required. A controller evaluation gap also latches, even if fresh data arrives on resumption.

Sensor, interlock, and actuator each run as a separate ROS process. The actuator independently expires its permit after 100 ms without an advancing renewal. It requires a new disable before accepting an enable after lease expiry, malformed input, or actuator startup. This makes controller loss and link-return behavior explicit rather than relying on a shutdown callback in the failing process.

Two verification layers exercise the same core:

1. **Deterministic model:** a 10 ms virtual grid, 20 ms sensor updates, enable at 200 ms, fault at 300 ms. Unit tests additionally run each of eight cases at eight injection phases. Exact watchdog boundaries, reset priority, nonfinite/out-of-range values, malformed envelopes, replay, and rearm behavior are tested directly.
2. **ROS integration:** Jazzy in the pinned official ROS container, Python 3.12, three child processes per case, real DDS messages, and same-host monotonic timestamps at 1 ms resolution. A commissioning reset clears any startup discovery/scheduling trip before enabling. Fault timing begins at the sensor's application acknowledgement; controller loss begins before the kill request. The first disabled actuator report ends the interval. Beam must remain off for 200 ms before clear/reset/enable recovery is exercised.

One-shot command/acknowledgement traffic has reliable volatile delivery without a lifespan; continuous sensor/permit/status traffic has depth 1 and a 50 ms lifespan. Integration testing showed why applying that short lifespan to a one-shot acknowledgement could lose the measurement event when the observer was briefly descheduled. The final profiles distinguish these traffic patterns.

## Reference campaign results

The following values come from the checked-in [model CSV](../results/reference/model/campaign.csv) and [ROS CSV](../results/reference/ros/campaign.csv). The full JSON files retain settings, environment metadata, and traces. All cases established beam on before injection, matched the expected state/cause, and held the actuator off during the observation window.

| Case | Expected / actual state | Model actuator response, ms | ROS controller response, ms | ROS actuator response, ms | Result |
| --- | --- | ---: | ---: | ---: | --- |
| Lost signal | `TRIPPED` / `TRIPPED` | 80 | 89 | 89 | PASS |
| Stuck diagnostic value | `TRIPPED` / `TRIPPED` | 100 | 114 | 114 | PASS |
| Temperature out of range | `TRIPPED` / `TRIPPED` | 0 | 17 | 17 | PASS |
| Reported sensor power loss | `POWER_OFF` / `POWER_OFF` | 0 | 11 | 12 | PASS |
| Controller process killed | `UNAVAILABLE` / `UNAVAILABLE` | 90 | — | 100 | PASS |
| Guard open | `TRIPPED` / `TRIPPED` | 0 | 7 | 7 | PASS |
| Cooling loss | `TRIPPED` / `TRIPPED` | 0 | 14 | 15 | PASS |
| Repeated acquisition sequence | `TRIPPED` / `TRIPPED` | 80 | 88 | 89 | PASS |

`UNAVAILABLE` is an observer label, not a controller state emitted after it dies. A dash means no controller response can be measured. Model responses of 0 ms mean that injection and decision occur in the same virtual tick. The live 500 ms acceptance limit is a software integration criterion independent of the tighter deterministic budgets. Observed delays are host-dependent samples, not worst-case bounds or physical beam-stop times.

Local verification passes **30 standard-library unit tests**, including **64 phase-varied fault trials**, and **all eight separate-process ROS subtests**, including recovery checks for surviving controllers. Package installation, colcon build, lint, and formatting are checked separately. GitHub Actions is configured to repeat verification and upload each run's evidence; its current status belongs to the workflow run, not this static report.

## Limits and assessment

Stuck-value coverage is deliberately narrow: freezing an exercised diagnostic bit is detectable; a plausible frozen temperature with a healthy independent diagnostic is not. No claim of general stuck-sensor detection is made. `power_loss` models a reported power diagnostic; killing the controller tests loss of its execution/output. Total host or actuator power loss cannot be verified by a watchdog running on that same failed computer.

Reception timestamps and advancing sequences do not prove source age or publisher identity. DDS and OS scheduling are not hard-real-time; a scheduling pause can legitimately trip this bench. Session negotiation, redundant/diverse channels, physical actuator feedback and stopping delay, persistent event logs, security, probability-of-failure analysis, and independent safety assessment are outside scope.

Within those limits, the bench demonstrates the requested permit/inhibit/reset sequence, all four required fault categories, measured and simulated expected-versus-actual records, and repeatable recovery behavior. The [five-week plan](plan.md) retains a reserve week for independent review and reproduction on a second machine.
