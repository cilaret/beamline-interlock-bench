# ROS 2 interface and operation

## Nodes and topics

`ros2 launch beamline_bench bench.launch.py` starts `/bench/sensor`, `/bench/interlock`, and `/bench/actuator`. All topic names are relative in code, so remapping the namespace isolates test instances. Each node runs in a separate process with a single-threaded executor.

Every message uses `std_msgs/msg/String`. Sensor and permit payloads are small JSON objects with exact field sets and strict type checks. This keeps one `ament_python` package sufficient for the bench. A production interface would need a separately specified transport and message contract.

| Topic | Publisher → subscriber | Payload |
| --- | --- | --- |
| `/bench/sensors` | Sensor → interlock | `{"sequence":1,"temperature_c":25.0,"guard_closed":true,"cooling_ok":true,"power_ok":true,"proof_bit":false}` |
| `/bench/permit` | Interlock → actuator | `{"sequence":1,"permit":false}` |
| `/bench/status` | Interlock → observer | State, permit, current/latched causes, nullable command acceptance, `time_ms` |
| `/bench/actuator` | Actuator → observer | `beam_enabled`, `requires_rearm`, `time_ms` |
| `/bench/command` | Operator/test → interlock | Plain text command, not JSON |
| `/bench/fault` | Operator/test → sensor | Plain text fault name, not JSON |
| `/bench/fault_state` | Sensor → observer | `fault` and monotonic `time_ms` when injection was applied |

Valid commands: `enable`, `disable`, `inhibit`, `clear_inhibit`, `reset`.

Valid injected faults: `none`, `lost_signal`, `stuck_value`, `out_of_range`, `power_loss`, `guard_open`, `cooling_loss`, `repeated_sequence`. Fault selection replaces the prior injected fault. Simultaneous faults are tested directly in the core. `power_loss` is a sensor power diagnostic reporting false; the automated campaign also kills the controller process to test complete disappearance of its output.

## Clocks, delivery, and freshness

Sensor period: 20 ms. Controller/actuator timer period: 10 ms. Timers explicitly use `STEADY_TIME`; age calculations use `time.monotonic_ns()`. Enabling ROS simulated time does not pause watchdogs.

Sensors, permits, and periodic status publishers/subscribers use matching reliable, volatile, keep-last-depth-1 QoS with a 50 ms lifespan. Volatile delivery avoids giving a late subscriber an intentionally retained permit. Depth limits queued history; lifespan limits expired DDS samples. One-shot commands, fault injection, and injection acknowledgements use reliable, volatile depth-10 delivery without a lifespan: they must survive an observer being briefly descheduled. The [ROS QoS documentation](sources.md) explains these policies. Application watchdogs still decide freshness; no DDS deadline/liveliness callback is treated as a safety guarantee.

Sequence checks reject non-advancing sensor data without refreshing local reception time. Negative or boolean sequence numbers, string booleans, extra/missing JSON fields, and duplicate object keys are rejected. Invalid sensor frames trip; invalid permit frames disable and set the actuator rearm latch. Nonfinite temperature values are never permitted, even if a permissive JSON decoder accepts them.

The model has no source timestamp, publisher session identifier, distributed clock synchronization, or publisher authentication. Sequence numbers prevent simple replay refresh but are not cryptographic protections. Delayed advancing messages inside the accepted delivery window can still be treated as fresh on receipt. Use an isolated ROS domain and trusted publishers for this software bench. Do not connect the topics to equipment.

## Diagnostics and restart

Inspect `/bench/status` for `command_accepted` in the report produced by a command callback. Later timer reports set that field to null; it is not a durable command acknowledgement service. Inspect `/bench/actuator` to verify the actual simulated output.

After clearing an input fault: allow healthy dwell, send `reset`, verify `READY` and beam off, then send `enable`. After an inhibit: `clear_inhibit`, verify off, then a new `enable`.

After a controller/sensor process restart, restart the entire launch to reset sequence baselines. After an actuator-only restart while the controller remains enabled, the actuator will stay off until a fresh `disable` then `enable`. There is intentionally no automatic sequence-baseline reset on a lower number.

The live test runner uses a distinct namespace for each case, waits for discovery and healthy inputs, performs a commissioning reset to clear any trips during startup scheduling/discovery, confirms beam on before fault injection, and tears down all children after each case. Once enabled, an unexpected trip fails the precondition or outcome. It checks that the actuator stays off for a 200 ms observation window, then verifies clear/reset/enable recovery for surviving controllers. Timestamp ordering at 1 ms resolution is resolved using message arrival order within the single actuator publisher stream.
