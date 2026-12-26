import math
import unittest
from dataclasses import replace

from beamline_bench.campaign import CASES, run_case
from beamline_bench.core import Actuator, Command, Controller, Sample, Settings, State
from beamline_bench.simulation import Sensor


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.controller = Controller()
        self.sensor = Sensor()
        self.now_ms = 0

    def advance(self, until_ms, command=None, transform=None):
        status = None
        while self.now_ms <= until_ms:
            reading = self.sensor.sample(self.now_ms)
            if transform:
                reading = transform(reading)
            status = self.controller.step(
                self.now_ms, reading, command if self.now_ms == until_ms else None
            )
            self.now_ms += 10
        return status

    def start_beam(self):
        status = self.advance(200, Command.ENABLE)
        self.assertTrue(status.permit)
        return status

    def test_startup_and_early_enable_do_not_queue_a_start(self):
        self.assertEqual(self.controller.step(0).state, State.SAFE)
        status = self.advance(0, Command.ENABLE)
        self.assertFalse(status.command_accepted)
        status = self.advance(150)
        self.assertEqual(status.state, State.READY)
        self.assertFalse(status.permit)

    def test_fault_has_priority_over_enable_and_reset(self):
        self.start_beam()
        for command in (Command.ENABLE, Command.RESET):
            status = self.advance(
                self.now_ms, command, lambda sample: replace(sample, power_ok=False)
            )
            self.assertEqual(status.state, State.POWER_OFF)
            self.assertFalse(status.permit)
            self.assertFalse(status.command_accepted)

    def test_recovery_requires_dwell_then_reset_then_new_enable(self):
        self.start_beam()
        self.advance(210, transform=lambda sample: replace(sample, guard_closed=False))
        self.assertFalse(self.advance(220, Command.RESET).command_accepted)
        self.assertEqual(self.advance(320).state, State.TRIPPED)
        status = self.advance(330, Command.RESET)
        self.assertTrue(status.command_accepted)
        self.assertEqual(status.state, State.READY)
        self.assertFalse(status.permit)
        self.assertTrue(self.advance(340, Command.ENABLE).permit)

    def test_power_restoration_does_not_restart(self):
        self.start_beam()
        self.advance(210, transform=lambda sample: replace(sample, power_ok=False))
        status = self.advance(400)
        self.assertEqual(status.state, State.TRIPPED)
        self.assertIn("power_loss", status.latched_causes)
        self.assertFalse(status.permit)

    def test_inhibit_clear_and_disable_require_new_enable(self):
        self.start_beam()
        status = self.advance(210, Command.INHIBIT)
        self.assertEqual(status.state, State.INHIBITED)
        self.assertFalse(self.advance(220, Command.ENABLE).command_accepted)
        self.assertEqual(self.advance(230, Command.CLEAR_INHIBIT).state, State.READY)
        self.assertFalse(self.advance(240).permit)
        self.assertTrue(self.advance(250, Command.ENABLE).permit)
        self.assertEqual(self.advance(260, Command.DISABLE).state, State.READY)

    def test_signal_timeout_boundary_and_replayed_samples(self):
        self.start_beam()
        reading = self.controller.sample
        for now_ms in (210, 250, 299):
            self.assertTrue(self.controller.step(now_ms, reading).permit)
        status = self.controller.step(300, reading)
        self.assertFalse(status.permit)
        self.assertIn("signal_timeout", status.causes)

    def test_out_of_order_input_does_not_refresh_freshness(self):
        self.start_beam()
        reading = replace(self.controller.sample, sequence=0)
        status = self.controller.step(300, reading)
        self.assertIn("signal_timeout", status.causes)

    def test_stuck_diagnostic_with_fresh_sequence(self):
        self.start_beam()
        frozen_bit = self.controller.sample.proof_bit
        last_change = self.controller.last_proof_change_ms

        def transform(sample):
            return replace(sample, proof_bit=frozen_bit)

        self.assertTrue(self.advance(last_change + 110, transform=transform).permit)
        status = self.advance(last_change + 120, transform=transform)
        self.assertIn("proof_stuck", status.causes)
        self.assertFalse(status.permit)

    def test_constant_process_value_with_live_proof_is_healthy(self):
        self.start_beam()
        self.assertTrue(self.advance(2000).permit)

    def test_numeric_bounds_and_nonfinite_values(self):
        for temperature in (9.99, 60.01, math.nan, math.inf, -math.inf, 10**400):
            with self.subTest(temperature=temperature):
                controller = Controller()
                status = controller.step(0, Sample(0, temperature, True, True, True, False))
                self.assertIn("temperature_range", status.causes)
                self.assertFalse(status.permit)
        for temperature in (10.0, 60.0):
            status = Controller().step(0, Sample(0, temperature, True, True, True, False))
            self.assertNotIn("temperature_range", status.causes)

    def test_malformed_input_trips_and_latches(self):
        self.start_beam()
        status = self.controller.step(201, invalid_input=True)
        self.assertFalse(status.permit)
        self.assertIn("invalid_input", status.causes)
        self.assertEqual(self.advance(400).state, State.TRIPPED)

    def test_multiple_causes_are_retained_until_reset(self):
        self.start_beam()
        self.advance(210, transform=lambda sample: replace(sample, guard_closed=False))
        status = self.advance(220, transform=lambda sample: replace(sample, cooling_ok=False))
        self.assertEqual(set(status.latched_causes), {"guard_open", "cooling_loss"})

    def test_controller_restart_starts_without_permit(self):
        self.start_beam()
        status = Controller().step(500)
        self.assertEqual(status.state, State.SAFE)
        self.assertFalse(status.permit)

    def test_controller_stall_latches_even_when_a_fresh_sample_arrives(self):
        self.start_beam()
        status = self.controller.step(300, self.sensor.sample(300))
        self.assertFalse(status.permit)
        self.assertIn("controller_gap", status.latched_causes)

    def test_startup_requires_an_exercised_diagnostic(self):
        controller = Controller(Settings(healthy_dwell_ms=10))
        for now_ms in (0, 10, 20):
            status = controller.step(
                now_ms, Sample(now_ms, 25, True, True, True, False), Command.ENABLE
            )
            self.assertFalse(status.permit)
        status = controller.step(30, Sample(30, 25, True, True, True, True), Command.ENABLE)
        self.assertTrue(status.permit)

    def test_invalid_configuration_and_backward_time(self):
        for value in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                Settings(signal_timeout_ms=value)
        with self.assertRaises(ValueError):
            Settings(minimum_temperature_c=80, maximum_temperature_c=60)
        self.controller.step(100)
        with self.assertRaises(ValueError):
            self.controller.step(99)
        with self.assertRaises(ValueError):
            self.controller.step(101, command="enable")


class ActuatorTests(unittest.TestCase):
    def test_default_off_and_exact_lease_expiry(self):
        actuator = Actuator()
        self.assertFalse(actuator.step(0))
        actuator.step(1, 0, False)
        self.assertTrue(actuator.step(10, 1, True))
        self.assertTrue(actuator.step(109))
        self.assertFalse(actuator.step(110))

    def test_duplicate_and_reordered_enables_do_not_extend_lease(self):
        actuator = Actuator()
        actuator.step(0, 0, False)
        actuator.step(0, 10, True)
        actuator.step(50, 10, True)
        actuator.step(99, 9, True)
        self.assertFalse(actuator.step(100))
        self.assertFalse(actuator.step(101, 10, True))

    def test_disable_and_invalid_frames_fail_closed(self):
        actuator = Actuator()
        actuator.step(0, 0, False)
        actuator.step(0, 10, True)
        self.assertFalse(actuator.step(1, 9, False))
        self.assertTrue(actuator.step(2, 11, True))
        self.assertFalse(actuator.step(3, invalid_input=True))
        self.assertFalse(actuator.step(4))
        self.assertFalse(actuator.step(5, 12, "true"))

    def test_lease_expiry_does_not_restart_on_returning_enable(self):
        actuator = Actuator()
        self.assertFalse(actuator.step(0, 0, True))
        actuator.step(1, 1, False)
        self.assertTrue(actuator.step(2, 2, True))
        self.assertFalse(actuator.step(102))
        self.assertFalse(actuator.step(103, 3, True))
        self.assertFalse(actuator.step(104, 4, False))
        self.assertTrue(actuator.step(105, 5, True))

    def test_invalid_frame_requires_a_new_disable_before_enable(self):
        actuator = Actuator()
        actuator.step(0, 0, False)
        self.assertTrue(actuator.step(1, 1, True))
        actuator.step(2, invalid_input=True)
        self.assertFalse(actuator.step(3, 2, True))
        actuator.step(4, 3, False)
        self.assertTrue(actuator.step(5, 4, True))

    def test_backward_time_is_rejected(self):
        actuator = Actuator()
        actuator.step(100)
        with self.assertRaises(ValueError):
            actuator.step(99)


class CampaignTests(unittest.TestCase):
    def test_every_fault_at_multiple_injection_phases(self):
        for case in CASES:
            for injection_ms in range(300, 380, 10):
                with self.subTest(case=case.name, injection_ms=injection_ms):
                    result = run_case(case, injection_ms)
                    self.assertTrue(result["passed"], result)
                    self.assertFalse(result["actual_beam_enabled"])


if __name__ == "__main__":
    unittest.main()
