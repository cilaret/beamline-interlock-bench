# Beamline interlock bench

A small Python software bench for a **generic particle-accelerator beamline permit sequence**. Three ROS 2 nodes stand in for sensors, an interlock controller, and a beam-enable actuator. The same decision core runs without ROS for reproducible fault testing.

**Simulation only.** This is an educational machine-protection model, not a personnel protection system, certified safety controller, or implementation for operating an accelerator. It contains no company design data. Public sources inform the approach; all thresholds and timings are bench assumptions.

```mermaid
flowchart LR
    F[Fault injection] --> S[Sensor simulator]
    S -->|Samples and diagnostic bit| C[Interlock state machine]
    O[Operator commands] --> C
    C -->|Renewed permit lease| A[Actuator simulator]
    A --> B[Simulated beam enable]
    C --> R[Status and campaign records]
    A --> R
```

## What is here

- Six states, explicit enable/disable, operator inhibit, latched trips, healthy recovery dwell, and deliberate reset.
- Lost signal, stuck diagnostic value, out-of-range temperature, and power-loss injection, plus guard, cooling, and replay cases.
- An independent actuator lease: lost controller output drops beam enable and requires a new disable/enable sequence.
- Automated expected-versus-actual records, controller and actuator response times, CSV summaries, and JSON traces.
- Core tests, a real separate-process ROS campaign, a pinned ROS container, and GitHub Actions verification.

## Quick start: no ROS required

Python 3.10 or later; the core and campaign use only the standard library. From the repository root:

```bash
python3 -m unittest discover -s tests -v
python3 -m beamline_bench.campaign --output artifacts/model
```

Both commands exit nonzero on failure. Open `artifacts/model/campaign.csv` for the expected/actual comparison and `campaign.json` for settings and time traces. These times are **virtual-clock milliseconds**, not measured hardware response times.

## Run the ROS 2 bench

Target: ROS 2 Jazzy on Ubuntu 24.04. Docker provides a repeatable environment without installing ROS on the host:

```bash
docker build -t beamline-bench .
docker run --rm -it --name beamline-bench beamline-bench
```

In another terminal, observe the simulated actuator:

```bash
docker exec -it beamline-bench bash -c \
  'source /ws/install/setup.bash && ros2 topic echo /bench/actuator'
```

Use another container shell for commands:

```bash
docker exec -it beamline-bench bash
source /ws/install/setup.bash
ros2 topic pub --once /bench/command std_msgs/msg/String '{data: enable}'
ros2 topic pub --once /bench/fault std_msgs/msg/String '{data: stuck_value}'
```

Observe `beam_enabled: false` in the actuator's JSON payload. To recover, clear the fault, allow at least 100 ms of healthy samples, reset, then enable:

```bash
ros2 topic pub --once /bench/fault std_msgs/msg/String '{data: none}'
ros2 topic pub --once /bench/command std_msgs/msg/String '{data: reset}'
ros2 topic pub --once /bench/command std_msgs/msg/String '{data: enable}'
```

`ros2 topic pub` discovery normally takes longer than the dwell. If a reset is rejected, inspect `/bench/status`, wait for healthy inputs, and send it again. Commands are not queued for later acceptance. See [the ROS interface](docs/ros-interface.md) for all commands and faults.

### Automated ROS fault campaign

```bash
mkdir -p artifacts
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/artifacts:/results" \
  -e ROS_LOG_DIR=/tmp/ros-logs -e BENCH_ROS_OUTPUT=/results/ros beamline-bench \
  bash -c 'source /ws/install/setup.bash && python3 -m unittest discover -s ros_tests -v'
```

This launches three separate processes for each case, injects faults through DDS, kills the controller for its power-loss case, checks recovery, and writes measured results and logs to `artifacts/ros`. The live bench acceptance limit is 500 ms; the much tighter model budgets are specified separately. Neither is an accelerator protection requirement.

### Native ROS workspace

Place this repository at `~/bench_ws/src/beamline_bench`, source your Jazzy installation, and run:

```bash
cd ~/bench_ws
source /opt/ros/jazzy/setup.bash
colcon build --packages-select beamline_bench
source install/setup.bash
ros2 launch beamline_bench bench.launch.py
```

From the repository directory in a sourced shell, run the ROS campaign with `python3 -m unittest discover -s ros_tests -v`. Without ROS, this suite explicitly skips; the ordinary core tests still run.

## Read the engineering work

| Document | Purpose |
| --- | --- |
| [Requirements and traceability](docs/requirements.md) | Scope, assumptions, hazards, acceptance criteria, and test mapping |
| [State table](docs/state-machine.md) | Priority, permits, trip/reset behavior, and timing boundaries |
| [ROS interface](docs/ros-interface.md) | Topics, payloads, clocks, QoS, and restart procedure |
| [Short report](docs/report.md) | Method, observed results, and limitations |
| [Public sources](docs/sources.md) | Source links and what was actually used |
| [Five-week plan](docs/plan.md) | The proposed delivery rhythm and review gates |
| [Reference results](results/README.md) | Checked-in evidence and reproduction details |

The project deliberately stays at one Python package, three nodes, and two test layers. There is no hardware driver, UI, database, or custom ROS message build step.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e . ruff==0.14.10
.venv/bin/ruff check .
.venv/bin/ruff format --check .
python3 -m unittest discover -s tests -v
```

GitHub Actions runs Python 3.10/3.12 checks and the ROS Jazzy campaign, uploading fresh evidence for each run. Reference results are examples, not substitutes for running the tests after a change. Licensed under [Apache-2.0](LICENSE).
