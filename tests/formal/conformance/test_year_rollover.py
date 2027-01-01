"""Connect anniversary decisions and archive recovery to their checked references."""

import compression.zstd
import hashlib
import itertools
import pathlib
import unittest.mock

import peri_scribe.log_reading
import peri_scribe.logging
import peri_scribe.paths
import peri_scribe.season
import peri_scribe.sources.rollover
import peri_scribe.upload
import tests.formal.helpers.corpus
import tests.formal.helpers.fire_activity
import tests.formal.helpers.log_rotation
import tests.formal.helpers.oracle


def test_crosses_preserves_strict_area_and_observation_cutoffs() -> None:
    cases = list(
        itertools.product(
            (-604801, -604800, -1, 0),
            (-1, 0, 259199, 259200, 604799, 604800),
            (100, 2000, 4000),
            (0, 10, 11, 20, 21, 25, 26),
        ),
    )
    expected = tests.formal.helpers.oracle.evaluate(
        [
            f"crosses {before} {after} {area} {area + change}"
            for before, after, area, change in cases
        ],
        executable="oracleActivity",
    )
    for (before, after, area, change), (accepted,) in zip(cases, expected, strict=True):
        first, last = tests.formal.helpers.fire_activity.observations((
            (before, area),
            (after, area + change),
        ))
        assert peri_scribe.sources.rollover.crosses(
            first,
            last,
            tests.formal.helpers.fire_activity.ORIGIN,
        ) == bool(accepted)


def test_consolidate_months_recovers_every_checked_receipt(
    tmp_path: pathlib.Path,
) -> None:
    states = tests.formal.helpers.corpus.states(
        "YearRollover",
        "YearRollover",
        tmp_path / "model",
    )
    cases = {(state["receipt"], state["archive"], state["parts"]) for state in states}
    prefix = compression.zstd.compress(b'{"value":0}\n')
    record = compression.zstd.compress(b'{"value":1}\n')
    combined = prefix + record + record
    for index, (receipt, archive, parts) in enumerate(sorted(cases)):
        directory = tmp_path / str(index)
        directory.mkdir()
        path = directory / "2026-11.jsonl"
        target = path.with_suffix(".jsonl.zst")
        target.write_bytes(combined if "1" in archive else prefix)
        for number in tests.formal.helpers.log_rotation.numbers(parts):
            part = (
                directory / f"2026-11.{len(list(directory.iterdir())):012d}.jsonl.zst"
            )
            assert number == 1
            part.write_bytes(record)
        if receipt == "TRUE":
            path.with_suffix(".merge").write_text(
                f"{hashlib.sha256(prefix).hexdigest()}\n{hashlib.sha256(combined).hexdigest()}\n",
            )
        assert (
            b"".join(peri_scribe.log_reading.complete_lines(path))
            == b'{"value":0}\n{"value":1}\n{"value":1}\n'
        )
        peri_scribe.logging.consolidate_months(
            directory,
            peri_scribe.sources.rollover.boundary(tmp_path / "2027"),
        )
        assert list(directory.iterdir()) == [target]
        assert target.read_bytes() == combined


def test_prepare_resumes_each_durable_year_transition(tmp_path: pathlib.Path) -> None:
    states = tests.formal.helpers.corpus.states(
        "YearRollover",
        "YearRollover",
        tmp_path / "model",
    )
    cases = {
        tuple(
            state[key] == "TRUE"
            for key in ("seed", "initialized", "finished", "closed")
        )
        for state in states
    }
    for index, (seeded, collected, finished, closed) in enumerate(sorted(cases)):
        root = tmp_path / str(index)
        prior, live = root / "2026", root / "2027"
        archive = peri_scribe.paths.kmz_path(prior)
        archive.parent.mkdir(parents=True)
        archive.touch()
        if seeded:
            peri_scribe.season.initialize(live, prior)
        if collected:
            peri_scribe.season.collected(live)
        if finished:
            (prior / "finalized").touch()
        if closed:
            (prior / "closed").touch()
        with (
            unittest.mock.patch.object(peri_scribe.upload, "publish") as transfer,
            peri_scribe.season.leases(live, live=True) as owned,
        ):
            assert owned is not None
            peri_scribe.season.prepare(live, owned[1], owned[2], publish=True)
            if closed:
                transfer.assert_not_called()
            else:
                transfer.assert_called_once_with(prior, owned[2], annual_only=True)
        checkpoint = peri_scribe.season.read(live)
        assert checkpoint is not None
        assert checkpoint.inherited
        assert (checkpoint.collected_at is not None) == collected
        assert (prior / "finalized").exists()
        assert (prior / "closed").exists()
