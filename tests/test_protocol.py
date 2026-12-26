import json
import unittest

from beamline_bench.core import Sample
from beamline_bench.protocol import decode_permit, decode_sample, encode_permit, encode_sample


class ProtocolTests(unittest.TestCase):
    def test_round_trips(self):
        sample = Sample(42, 25.0, True, True, True, False)
        self.assertEqual(decode_sample(encode_sample(sample)), sample)
        self.assertEqual(decode_permit(encode_permit(42, False)), (42, False))

    def test_malformed_envelopes_are_rejected(self):
        for payload in ("null", "[]", "{", "{}", '{"sequence":1,"permit":true,"extra":0}'):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                decode_permit(payload)

    def test_truthy_strings_and_bool_sequences_are_rejected(self):
        for sequence, permit in ((1, "false"), (True, True), (-1, True), (1.0, True), (1, 1)):
            with self.subTest(sequence=sequence, permit=permit), self.assertRaises(ValueError):
                decode_permit(json.dumps({"sequence": sequence, "permit": permit}))

    def test_duplicate_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            decode_permit('{"sequence":1,"permit":false,"permit":true}')

    def test_bad_sensor_types_are_rejected(self):
        sample = json.loads(encode_sample(Sample(1, 25.0, True, True, True, False)))
        for field, value in (("guard_closed", "false"), ("temperature_c", True), ("sequence", -1)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                decode_sample(json.dumps({**sample, field: value}))


if __name__ == "__main__":
    unittest.main()
