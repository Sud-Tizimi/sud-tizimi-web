"""Shared field types for response schemas."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from pydantic import AfterValidator


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


# The database stores naive UTC. Marking the zone on the wire stops browsers
# from reading the value as local time.
UTCDatetime = Annotated[datetime, AfterValidator(_as_utc)]
