"""Shared filesystem locations keep readers independent of output generation."""

import contextvars
import datetime as dt
import pathlib
import zoneinfo


PACIFIC = zoneinfo.ZoneInfo("America/Los_Angeles")
REFERENCE: contextvars.ContextVar[dt.datetime | None] = contextvars.ContextVar(
    "assessment_time",
    default=None,
)
OFFLINE: contextvars.ContextVar[bool] = contextvars.ContextVar("offline", default=False)


def now() -> dt.datetime:
    """Return the local wall clock for calendar boundaries."""
    return dt.datetime.now(PACIFIC)


def logs_directory(year_directory: pathlib.Path) -> pathlib.Path:
    """Keep annual datasets together and support standalone journal stores.

    Args:
        year_directory: Annual dataset or standalone diagnostic store.

    Returns:
        The diagnostic and update log directory.
    """
    parent = (
        year_directory.parent
        if year_directory.name.isdecimal() and len(year_directory.name) == len("YYYY")
        else year_directory
    )
    return parent / "logs"


DATA_DIRECTORY = pathlib.Path("data")


def year_directory_path(base_dir: pathlib.Path, year: int) -> pathlib.Path:
    """Return the directory that holds *year*'s data under *base_dir*.

    Args:
        base_dir: The directory containing the annual datasets.
        year: The year whose data directory is returned.

    Returns:
        The path to the year's data directory.

    Examples:
        >>> year_directory_path(pathlib.Path("project/data"), 2025)
        PosixPath('project/data/2025')
    """
    return base_dir / str(year)


def year_for_year_directory(year_directory: pathlib.Path) -> int:
    """Return the year number that *year_directory* holds data for.

    Args:
        year_directory: The year directory, named for the year it holds data for.

    Returns:
        The year number.
    """
    return int(year_directory.name)


MAPS_DIRECTORY_NAME = "maps"


def kmz_filename(year: int) -> str:
    """Return the KMZ filename for *year*.

    Args:
        year: The year the output describes.

    Returns:
        The filename.

    Examples:
        >>> kmz_filename(2025)
        'PeriScribe Fires 2025.kmz'
    """
    return f"PeriScribe Fires {year}.kmz"


def kmz_path(year_directory: pathlib.Path) -> pathlib.Path:
    """Return the path of the KMZ output for *year_directory*.

    Args:
        year_directory: The year directory that holds the ``maps`` directory.

    Returns:
        The output KMZ path.

    Examples:
        >>> kmz_path(pathlib.Path("data/2025"))
        PosixPath('data/2025/maps/PeriScribe Fires 2025.kmz')
    """
    year = year_for_year_directory(year_directory)
    return year_directory / MAPS_DIRECTORY_NAME / kmz_filename(year)


REPORTS_DIRECTORY_NAME = "reports"


def markdown_report_path(year_directory: pathlib.Path) -> pathlib.Path:
    """Return the Markdown report path for *year_directory*.

    Args:
        year_directory: The year directory, whose name is the year.

    Returns:
        The report's output path.

    Examples:
        >>> markdown_report_path(pathlib.Path("data/2026"))
        PosixPath('data/2026/reports/PeriScribe Fires 2026.md')
    """
    year = year_for_year_directory(year_directory)
    return year_directory / REPORTS_DIRECTORY_NAME / f"PeriScribe Fires {year}.md"
