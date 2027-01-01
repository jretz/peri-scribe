"""Move the single deployment's log directory and verify the complete byte streams.

Stop all writers before invoking this script. A restart continues from whichever side
of the directory rename exists. The original yearly snapshots stay in place.
"""

import argparse
import compression.zstd
import datetime as dt
import hashlib
import json
import pathlib

import peri_scribe.log_reading
import peri_scribe.logging
import peri_scribe.pipeline_state
import peri_scribe.season


def inventory(directory: pathlib.Path) -> dict[str, str]:
    """Hash the logical contents of both log series without loading whole months.

    Args:
        directory: Original or migrated log directory.

    Returns:
        One digest per series and month in reader order.
    """
    months = {
        path.name[:7] + ".jsonl"
        for path in peri_scribe.log_reading.log_paths(directory)
    }
    months.update(
        path.name.removesuffix(".zst")
        for path in directory.glob("????-??-fire-updates.jsonl*")
        if path.suffix in {".jsonl", ".zst"}
    )
    result = {}
    for month in sorted(months):
        digest = hashlib.sha256()
        for part in peri_scribe.log_reading.log_components(directory / month):
            opener = compression.zstd.open if part.suffix == ".zst" else open
            with opener(part, "rb") as source:
                while block := source.read(1024 * 1024):
                    digest.update(block)
        result[month] = digest.hexdigest()
    return result


def last_collection(directory: pathlib.Path) -> dt.datetime:
    """Find completed fetches even in runs that skipped downstream stages.

    Args:
        directory: Retained deployment logs.

    Returns:
        The most recent completed fetch from the diagnostic logs.

    Raises:
        SystemExit: The logs do not establish a valid offline assessment time.
    """
    for path in reversed(peri_scribe.log_reading.log_paths(directory)):
        latest = None
        for line in peri_scribe.log_reading.complete_lines(path):
            if b"Finished phase" in line:
                record = json.loads(line)
                if (
                    record.get("phase_path") == "fetch"
                    and record.get("status") == "completed"
                ):
                    latest = dt.datetime.fromisoformat(record["timestamp"])
        if latest is not None:
            return latest
    message = "No completed fetch in the retained logs"
    raise SystemExit(message)


def migrate(root: pathlib.Path) -> None:
    """Move the annual logs once and check every month before declaring completion.

    Args:
        root: Directory containing the original 2026 deployment.

    Raises:
        SystemExit: The data is absent, busy, ambiguous or fails verification.
    """
    year = root / "2026"
    source = year / "logs"
    target = root / "logs"
    if not (year / "sources").is_dir() or source.is_dir() == target.is_dir():
        message = "Expected 2026 sources and exactly one log directory"
        raise SystemExit(message)
    with peri_scribe.pipeline_state.run_lock(year) as acquired:
        if not acquired:
            message = "A writer is using the 2026 dataset"
            raise SystemExit(message)
        before = inventory(source if source.exists() else target)
        if source.exists():
            source.rename(target)
        if peri_scribe.season.read(year) is None:
            peri_scribe.season.save(
                year,
                peri_scribe.season.Season(collected_at=last_collection(target)),
            )
        for suffix in ("", "-fire-updates"):
            peri_scribe.logging.append_monthly_records(target, (), suffix=suffix)
        if inventory(target) != before:
            message = "Verification failed. Check the backup before restarting."
            raise SystemExit(message)
        print(f"Verified {len(before)} monthly streams in {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=pathlib.Path, default=pathlib.Path("data"))
    migrate(parser.parse_args().data_dir)
