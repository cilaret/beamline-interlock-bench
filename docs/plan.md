# Suggested five-week delivery rhythm

This is an execution/review plan, not a claim that this repository took five weeks to produce. A working implementation and reference campaign are already included.

| Week | Work | Exit criterion |
| --- | --- | --- |
| 1 | Review public sources; define scope, assumptions, small hazard review, requirement IDs, state/priority table, and acceptance criteria | Requirements and state table reviewed; timings clearly identified as bench values |
| 2 | Implement ROS-independent state machine, strict envelopes, sensor model, and actuator lease | Unit tests cover startup, faults, timing boundaries, reset/inhibit, and no automatic restart |
| 3 | Wrap the core in three ROS 2 nodes; add launch, container, and topic documentation | Package builds with colcon; normal enable/disable sequence runs across separate processes |
| 4 | Run deterministic and live fault campaigns; inspect traces; write short report and reproduction instructions | All required faults have expected/actual outcomes and response times; report acknowledges limits; CI configured |
| 5 | Reserve for failed-case diagnosis, review corrections, and reproduction on a second machine | Outstanding findings resolved or explicitly recorded; repository and report agree with final evidence |

Keep scope fixed: no hardware integration, safety certification, bespoke GUI, or facility-specific design. A useful reserve-week task is an independent review of the fault oracle and a rerun on another host, rather than adding features.
