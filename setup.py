from setuptools import find_packages, setup

setup(
    name="beamline_bench",
    version="0.1.0",
    packages=find_packages(exclude=["tests", "ros_tests"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/beamline_bench"]),
        ("share/beamline_bench", ["package.xml"]),
        ("share/beamline_bench/launch", ["launch/bench.launch.py"]),
    ],
    install_requires=["setuptools"],
    python_requires=">=3.10",
    maintainer="Beamline Bench contributors",
    maintainer_email="121041804+cilaret@users.noreply.github.com",
    description="Generic accelerator interlock and permit software bench",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "bench-campaign = beamline_bench.campaign:main",
            "sensor_node = beamline_bench.ros_nodes:sensor_main",
            "interlock_node = beamline_bench.ros_nodes:interlock_main",
            "actuator_node = beamline_bench.ros_nodes:actuator_main",
        ]
    },
)
