# Reference evidence

`reference/model/campaign.csv` and `campaign.json` are a deterministic run of the code in this repository. `reference/ros/campaign.csv` and `campaign.json` are one successful real ROS 2 Jazzy run recorded on 26 December 2026 using three separate node processes per fault. Neither file is hand-entered test data.

The CSV files provide expected/actual states and causes, beam outcome, response time, acceptance budget, precondition, sustained-off check, and pass/fail. JSON adds metadata and full observation traces. The ROS trace snapshot ends before recovery; the runner also asserts healthy clear/reset/enable recovery before marking its subtest complete. Any recovery assertion failure changes that row to failed before export. A startup or execution error is recorded as a failed case with an error message rather than a fabricated latency.

## Reproduce

Ordinary runs write to ignored `artifacts/` rather than replacing the reference evidence:

```bash
python3 -m unittest discover -s tests -v
python3 -m beamline_bench.campaign --output artifacts/model
docker build -t beamline-bench .
mkdir -p artifacts
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/artifacts:/results" \
  -e ROS_LOG_DIR=/tmp/ros-logs -e BENCH_ROS_OUTPUT=/results/ros beamline-bench \
  bash -c 'source /ws/install/setup.bash && python3 -m unittest discover -s ros_tests -v'
```

To intentionally refresh the reference baseline, use `--output results/reference/model` and mount `results/reference` instead of `artifacts` for ROS. Inspect all failures, review the changed CSV/JSON, and update the report's measured table together. Numeric ROS latencies will vary; compare behavior and acceptance limits rather than requiring byte-identical results. Virtual-clock outputs should be reproducible for the same Python version and code.

The local reference run is evidence of software behavior on one host. No hardware timings, certification, or deterministic DDS scheduling are inferred. Fresh GitHub Actions artifacts are associated with their own commit/run. Empty node logs from successful reference tests are ignored; failures from a new run retain logs in its output directory.
