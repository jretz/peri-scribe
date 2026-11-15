"""Build inputs for time tests."""

from __future__ import annotations

import datetime as dt


def utc(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int = 0,
    *,
    second: int = 0,
) -> dt.datetime:
    """Return an aware UTC datetime.

    Args:
        year: The year.
        month: The month.
        day: The day.
        hour: The hour.
        minute: The minute.
        second: The second.

    Returns:
        The datetime.
    """
    return dt.datetime(
        year,
        month,
        day,
        hour,
        minute,
        second,
        tzinfo=dt.UTC,
    )
