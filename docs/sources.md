# Public sources and design provenance

Reviewed on 26 December 2026. Only public material is used. The project does not reproduce a company's protection architecture, licensed standard text, or accelerator-specific thresholds. Source-inspired principles and local design choices are separated below.

| Source | Use in this project | What is not inferred |
| --- | --- | --- |
| IEC, [Safety and functional safety](https://www.iec.ch/functional-safety) | General lifecycle framing: requirements, implementation, and verification | Conformance, SIL, or any numeric timing target |
| IEC, [Functional Safety FAQ](https://www.iec.ch/functional-safety/faq) | Documentation/verification context and the need to derive functions from hazards | A substitute for purchasing/reviewing the complete normative IEC 61508 series |
| B. Puccio et al., [The CERN Beam Interlock System: Principle and Operational Experience](https://proceedings.jacow.org/IPAC10/html/auth3339.htm), IPAC 2010, WEPEB073, pp. 2866–2868; [CERN record](https://cds.cern.ch/record/1277643) | Public example of combined subsystem permissions, fault-driven withdrawal, and verification before operation | CERN topology, redundancy, hardware implementation, or response requirements |
| CERN, [Machine Interlocks](https://mpe.web.cern.ch/machine-interlocks/) | Context for generic equipment health, cooling/temperature interlocks, and stopping/inhibiting beam on equipment faults | That a Python/ROS model can replace dedicated accelerator protection electronics |
| ROS 2 Jazzy, [Ubuntu installation](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html) | Ubuntu 24.04 / Jazzy target platform | Portability verification on other distributions |
| ROS 2 Jazzy, [Quality of Service settings](https://docs.ros.org/en/jazzy/Concepts/Intermediate/About-Quality-of-Service-Settings.html) | Reliable/volatile delivery, queue depth, lifespan, and compatible topic profiles | Hard-real-time or functional-safety certification of DDS |

The ROS documentation site and CERN document server sometimes present anti-bot pages. ROS documentation was also checked in the official repository: [installation source](https://github.com/ros2/ros2_documentation/blob/jazzy/source/Installation/Ubuntu-Install-Debs.rst) and [QoS source](https://github.com/ros2/ros2_documentation/blob/jazzy/source/Concepts/Intermediate/About-Quality-of-Service-Settings.rst). The JACoW proceedings page provides the accelerator paper's public abstract and bibliographic record.

The state names, commands, range 10–60 °C, proof bit, 20/10 ms node periods, 100/120 ms watchdogs, 100 ms recovery dwell, and 500 ms live-test acceptance were selected solely for an observable software demonstration. They are not numbers taken from IEC or CERN. The code and documents are original project material; linked publications retain their own rights.
