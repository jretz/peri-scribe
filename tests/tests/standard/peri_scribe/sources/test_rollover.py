"""Distinguish growing December fires from administrative updates."""

import datetime as dt
import pathlib
import unittest.mock

import geopandas
import pytest
import shapely

import peri_scribe.fires.sources
import peri_scribe.geo.package
import peri_scribe.models
import peri_scribe.season
import peri_scribe.sources.feed_state
import peri_scribe.sources.feeds
import peri_scribe.sources.rollover
import peri_scribe.sources.snapshots
import spatial_data.product_cache


START = dt.datetime(2027, 1, 1, 8, tzinfo=dt.UTC)
DAY = dt.timedelta(days=1)
SAMPLE = peri_scribe.sources.rollover.Sample


@pytest.mark.parametrize(
    ("days", "growth", "expected"),
    [
        (0, 10, False),
        (0, 11, True),
        (2, 15, True),
        (3, 15, False),
        (6, 21, True),
        (7, 100, False),
    ],
)
def test_eligible_requires_growth_on_one_consistent_basis(
    days: int,
    growth: int,
    *,
    expected: bool,
) -> None:
    prior = SAMPLE(
        observed=START - DAY,
        discovery=START - DAY,
        reported=2000,
        mapped=None,
    )
    later = SAMPLE(
        observed=START + days * DAY,
        discovery=None,
        reported=2000 + growth,
        mapped=10000,
    )
    assert (
        peri_scribe.sources.rollover.eligible([prior, later], START, known=True)
        is expected
    )


def test_eligible_excludes_known_and_dormant_fires_and_accepts_new_ones() -> None:
    missing = SAMPLE(observed=None, discovery=None, reported=None, mapped=None)
    today = SAMPLE(observed=START, discovery=None, reported=None, mapped=600)
    assert not peri_scribe.sources.rollover.eligible(
        [missing],
        START,
        known=True,
    )
    assert peri_scribe.sources.rollover.eligible([missing, today], START, known=False)
    assert not peri_scribe.sources.rollover.eligible([today], START, known=True)
    current = SAMPLE(observed=START, discovery=START, reported=None, mapped=600)
    assert peri_scribe.sources.rollover.eligible([current], START, known=False)
    old = SAMPLE(
        observed=START - 30 * DAY,
        discovery=START - 30 * DAY,
        reported=None,
        mapped=400,
    )
    last = SAMPLE(observed=START - DAY, discovery=None, reported=None, mapped=400)
    assert not peri_scribe.sources.rollover.eligible(
        [old, last, today],
        START,
        known=True,
    )
    active = SAMPLE(observed=START - DAY, discovery=None, reported=None, mapped=500)
    assert peri_scribe.sources.rollover.eligible(
        [old, active, today],
        START,
        known=True,
    )
    assert not peri_scribe.sources.rollover.eligible([old, today], START, known=True)


def test_seed_preserves_complete_histories_only_for_growing_fires(
    tmp_path: pathlib.Path,
) -> None:
    previous, current = tmp_path / "2026", tmp_path / "2027"
    feed = peri_scribe.sources.feeds.CA_PERIMETERS_FEED
    frame = geopandas.GeoDataFrame(
        {
            "OBJECTID": [1, 2, 3],
            "incident_name": ["Growing", "Correction", "Dormant"],
            "incident_number": [
                "2026-CATEST-001",
                "2026-CATEST-002",
                "2026-CATEST-003",
            ],
            "mission": [""] * 3,
            "GlobalID": ["a", "b", "c"],
            "displayStatus": ["active"] * 3,
            "poly_DateCurrent": [START - DAY, START - DAY, START - 30 * DAY],
            "FireDiscoveryDate": [START - DAY, START - DAY, START - 30 * DAY],
            "area_acres": [100, 200, 300],
        },
        geometry=[shapely.box(i, 30, i + 0.01, 30.01) for i in range(-121, -118)],
        crs="EPSG:4326",
    )
    snapshot = peri_scribe.sources.snapshots.SourceFile(
        serial_number=0,
        last_edit_timestamp=1000,
    )
    peri_scribe.sources.rollover.publish_frame(
        previous / "sources" / feed.name / snapshot.relative_path,
        feed.name,
        frame,
    )
    january = frame.iloc[[0]].copy()
    january["OBJECTID"] = 4
    january["incident_name"] = "Overnight"
    january["incident_number"] = "2027-CATEST-004"
    january["GlobalID"] = "d"
    january["poly_DateCurrent"] = START
    january["FireDiscoveryDate"] = START
    later = peri_scribe.sources.snapshots.SourceFile(
        serial_number=1,
        last_edit_timestamp=2000,
    )
    peri_scribe.sources.rollover.publish_frame(
        previous / "sources" / feed.name / later.relative_path,
        feed.name,
        january,
    )
    peri_scribe.season.initialize(current, previous)
    previous.rename(tmp_path / "detached")
    directory = current / "sources" / feed.name
    assert not peri_scribe.sources.snapshots.existing_source_files(directory)
    baseline = peri_scribe.sources.feed_state.read_current_features(directory, feed)
    assert baseline is not None
    assert list(baseline["OBJECTID"]) == [1, 2, 3, 4]
    frame["poly_DateCurrent"] = START + DAY
    frame["area_acres"] = [155, 201, 303]
    peri_scribe.sources.rollover.publish_frame(
        directory / snapshot.relative_path,
        feed.name,
        frame,
    )
    raw = peri_scribe.fires.sources.read_fire_sources(current / "sources")
    groups = peri_scribe.fires.sources.group_fire_sources(raw)
    with spatial_data.product_cache.scope(tmp_path / "products.sqlite", "year"):
        selected = peri_scribe.sources.rollover.select(current, groups)
        assert peri_scribe.sources.rollover.select(current, groups) == selected
    assert sorted(fire.name for fire in selected.fires) == ["Growing", "Overnight"]
    assert {groups.records[i].observed_at for i in selected.groups[0]} == {
        START - DAY,
        START + DAY,
    }
    assert peri_scribe.sources.rollover.select(current, groups) == selected
    with (
        unittest.mock.patch.object(
            peri_scribe.sources.rollover,
            "evidence",
            return_value=(),
        ),
        pytest.raises(ValueError, match="disagree"),
    ):
        peri_scribe.sources.rollover.select(current, groups)


def test_sample_measures_a_perimeter_when_acreage_is_absent() -> None:
    row = peri_scribe.geo.package.FireRowRecord(
        record=peri_scribe.models.FireRecord(
            name="Fire",
            status=peri_scribe.models.FireStatus.ACTIVE,
            geometry=shapely.box(-121, 37, -120.99, 37.01),
        ),
        source_name=peri_scribe.sources.feeds.CA_PERIMETERS_FEED.name,
        object_id=1,
        attributes={},
    )
    sample = peri_scribe.sources.rollover.sample(row)
    assert sample.mapped is not None
    assert sample.mapped > 0
    assert sample.reported is None
