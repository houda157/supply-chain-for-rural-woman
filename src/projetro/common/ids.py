"""Canonical identifier codecs for the two decoupled time axes.

- M1 strategic periods use ``m1_period_id``.
- M2-M6 operational periods use ISO ``week_id`` = ``YYYY-Www``.
Never equate the two merely because both are called ``t``.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

_WEEK_RE = re.compile(r"^(\d{4})-W(\d{2})$")


def make_week_id(year: int, week: int) -> str:
    if not (1 <= int(week) <= 53):
        raise ValueError(f"week must be in 1..53, got {week}")
    return f"{int(year):04d}-W{int(week):02d}"


def parse_week_id(week_id: str) -> tuple[int, int]:
    m = _WEEK_RE.match(str(week_id).strip())
    if not m:
        raise ValueError(f"invalid week_id {week_id!r}, expected YYYY-Www")
    year, week = int(m.group(1)), int(m.group(2))
    if not (1 <= week <= 53):
        raise ValueError(f"invalid week in week_id {week_id!r}")
    return year, week


def make_m1_period_id(freq: str, year: int, index: int) -> str:
    """freq in {'month','week'}; index is 1-based within the planning year."""
    freq = freq.lower()
    if freq == "month":
        if not (1 <= int(index) <= 12):
            raise ValueError("month index must be 1..12")
        return f"{int(year):04d}-M{int(index):02d}"
    if freq == "week":
        return make_week_id(year, index)
    raise ValueError(f"unsupported m1 frequency {freq!r}")


def make_run_id(model_version: str = "v0", now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    return f"{model_version}-{now.strftime('%Y%m%dT%H%M%SZ')}"
