# State table

`permit` is the controller's requested authorization. `beam_enabled` is the actuator's separately leased output; it may remain false even if the controller requests a permit following a transport fault. Both are observable.

## Priority and output

The controller validates/ingests any new sample, evaluates faults, updates the healthy dwell, processes one command, and derives state in this order of priority:

| Priority | Condition | State | Permit |
| --- | --- | --- | --- |
| 1 | Most recent accepted sample reports no power | `POWER_OFF` | false |
| 2 | Any retained trip cause | `TRIPPED` | false |
| 3 | Operator inhibit set | `INHIBITED` | false |
| 4 | Missing/unhealthy inputs, proof not yet exercised, or dwell incomplete | `SAFE` | false |
| 5 | Healthy and explicit enable accepted | `BEAM_ON` | true |
| 6 | Healthy, armed, and no beam request | `READY` | false |

At boot, missing inputs hold `SAFE` without a trip latch. Once an input has been accepted, faults are latched. A malformed first input also latches. After loss of a previously received signal, the state is `TRIPPED`. Power restoration leaves `TRIPPED` until reset; it never resumes the old beam request. A stale sample still reporting power loss leaves the displayed state `POWER_OFF`, with timeout causes also visible.

## Events and commands

| Event / command | Preconditions | Result |
| --- | --- | --- |
| First healthy sample | No retained trips | Start dwell; hold `SAFE` |
| Healthy dwell reaches 100 ms | Proof transition observed; no trips/inhibit | `READY` |
| `enable` | Healthy dwell complete, no trips/inhibit | `BEAM_ON`; otherwise rejected with no pending start |
| Any fault | Any state after first sample, or malformed input at boot | Clear beam request, retain causes, enter trip/power state |
| `disable` | Any state | Clear beam request; always accepted |
| `inhibit` | Any state | Set operator inhibit and clear beam request; always accepted |
| `clear_inhibit` | Any state | Clear only operator inhibit; never sets beam request |
| `reset` | No current faults, healthy dwell complete, proof exercised | Clear retained causes and beam request; leave `READY`, or `INHIBITED` if operator inhibit remains |
| `reset` with a fault/dwell incomplete | Any | Rejected; trip remains |
| Inputs recover | Retained trip exists | Remain `TRIPPED`; a reset and a new enable are required |
| Controller callback gap ≥100 ms | At least one sample previously received | Latch `controller_gap`, including when a fresh sample arrives on resume |

The trip cause set accumulates until reset. `causes` describes currently evaluated faults; `latched_causes` retains historical faults. Operator inhibit is an explicit operator flag, not a trip cause. Unknown command strings are ignored by the ROS adapter and logged; the core rejects unknown command types.

```mermaid
stateDiagram-v2
    [*] --> SAFE
    SAFE --> READY: healthy dwell and proof exercised
    READY --> BEAM_ON: enable
    BEAM_ON --> READY: disable
    READY --> INHIBITED: inhibit
    BEAM_ON --> INHIBITED: inhibit
    INHIBITED --> READY: clear_inhibit and healthy
    SAFE --> TRIPPED: fault after input / malformed frame
    READY --> TRIPPED: fault
    BEAM_ON --> TRIPPED: fault
    INHIBITED --> TRIPPED: fault
    TRIPPED --> READY: healthy dwell then reset
    BEAM_ON --> POWER_OFF: reported power loss
    POWER_OFF --> TRIPPED: power restored
```

The diagram shows the common paths. The priority and event tables define behavior for all states, including simultaneous power loss and operator commands.

## Actuator lease

The actuator begins disabled and requires an advancing disabled permit before it can honor an advancing enabled permit. It evaluates its own watchdog every 10 ms. At permit age ≥100 ms it disables and sets `requires_rearm`; returning enabled frames alone cannot clear this latch. A malformed permit likewise disables and requires rearming. A fresh disabled frame clears the latch; a subsequent fresh enabled frame may energize the simulated output. Duplicate/reordered enables never refresh the lease; even an old disable is allowed to turn output off, but cannot clear the rearm latch.

Controller and sensor sequence numbers live only for the life of their process. For a full restart, restart all three nodes. After only a permit-link outage, issue `disable`, confirm the actuator is off and rearmed, then issue `enable`. A controller stall additionally requires healthy dwell and `reset`. There is no persistent beam request or automatic restart service.
