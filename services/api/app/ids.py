from __future__ import annotations

import secrets
import time
import uuid


def new_uuid7() -> uuid.UUID:
    """Generate a time-sortable UUIDv7 identifier."""
    unix_ts_ms = time.time_ns() // 1_000_000
    rand_a = secrets.randbits(12)
    rand_b = secrets.randbits(62)
    value = (
        ((unix_ts_ms & 0xFFFFFFFFFFFF) << 80) | (0x7 << 76) | (rand_a << 64) | (0b10 << 62) | rand_b
    )
    return uuid.UUID(int=value)
