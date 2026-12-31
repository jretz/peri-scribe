import datetime as dt
import itertools

import peri_scribe.presentation.text
import tests.formal.helpers.oracle
import tests.formal.helpers.sparse_evidence


def test_latest_discovery_time_matches_latest_reported_evidence() -> None:
    histories = tests.formal.helpers.sparse_evidence.discovery_histories()
    pairs = list(itertools.product(histories, repeat=2))
    expected = tests.formal.helpers.oracle.evaluate(
        [f"discovery | {perimeters} | {points}" for perimeters, points in pairs],
        executable="oraclePresentation",
    )
    for (perimeters, points), (value,) in zip(pairs, expected, strict=True):
        actual = peri_scribe.presentation.text.latest_discovery_time(
            histories[perimeters],
            histories[points],
        )
        if value == tests.formal.helpers.sparse_evidence.MISSING:
            assert actual is None, (perimeters, points)
        else:
            discovery = tests.formal.helpers.sparse_evidence.ORIGIN + dt.timedelta(
                seconds=value,
            )
            assert actual == discovery, (perimeters, points)


def test_prepare_history_matches_sparse_evidence_and_dated_visibility_proofs() -> None:
    cases = tests.formal.helpers.sparse_evidence.cases()
    expected = tests.formal.helpers.oracle.evaluate(
        [case.command() for case in cases],
        executable="oraclePresentation",
    )
    for case, outcome in zip(cases, expected, strict=True):
        tests.formal.helpers.sparse_evidence.check(case, outcome)
