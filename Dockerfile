FROM ros:jazzy-ros-base@sha256:72ddfbf080e5aa3f12270626523dbfd8f38a2becb494ef19d40850196bf33adb
WORKDIR /ws/src/beamline_bench
COPY . .
RUN /bin/bash -c 'source /opt/ros/jazzy/setup.bash && cd /ws && colcon build --packages-select beamline_bench'
CMD ["bash", "-c", "source /ws/install/setup.bash && ros2 launch beamline_bench bench.launch.py"]
