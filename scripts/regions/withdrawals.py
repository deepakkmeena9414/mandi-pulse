"""The append-only list of photo bytes removed after a rights-holder request."""

import json
import re
from pathlib import Path

WITHDRAWAL_LIST = Path(__file__).with_name("withdrawn.json")


def photo_hashes(value: object) -> set[str]:
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not re.fullmatch(r"[0-9a-f]{64}", item) for item in value
    ) or len(value) != len(set(value)):
        raise ValueError("Invalid withdrawn photo hashes")
    return set(value)


def read_withdrawals(path: Path) -> set[str]:
    return photo_hashes(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else set()
