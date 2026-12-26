from launch_ros.actions import Node

from launch import LaunchDescription


def generate_launch_description():
    return LaunchDescription(
        [
            Node(
                package="beamline_bench", executable=executable, namespace="bench", output="screen"
            )
            for executable in ("sensor_node", "interlock_node", "actuator_node")
        ]
    )
