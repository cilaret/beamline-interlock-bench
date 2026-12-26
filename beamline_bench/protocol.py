"""Small, strictly validated JSON envelopes carried by ROS std_msgs/String."""

import json
from dataclasses import asdict

from beamline_bench.core import Sample


def _object(payload: str, fields: set[str]) -> dict:
    def unique_object(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                raise ValueError("duplicate JSON field")
            result[name] = value
        return result

    try:
        value = json.loads(payload, object_pairs_hook=unique_object)
    except (ValueError, TypeError, RecursionError) as error:
        raise ValueError("invalid JSON envelope") from error
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("unexpected envelope fields")
    return value


def encode_sample(sample: Sample) -> str:
    return json.dumps(asdict(sample), allow_nan=False)


def decode_sample(payload: str) -> Sample:
    return Sample(**_object(payload, set(Sample.__dataclass_fields__)))


def encode_permit(sequence: int, permit: bool) -> str:
    return json.dumps({"sequence": sequence, "permit": permit})


def decode_permit(payload: str) -> tuple[int, bool]:
    value = _object(payload, {"sequence", "permit"})
    if type(value["sequence"]) is not int or value["sequence"] < 0:
        raise ValueError("invalid sequence")
    if type(value["permit"]) is not bool:
        raise ValueError("invalid permit")
    return value["sequence"], value["permit"]
