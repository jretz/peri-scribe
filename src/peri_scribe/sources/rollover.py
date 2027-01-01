"""Separate feed comparison data from the fire histories eligible for a year.

[Year rollover](../../../docs/algorithms/year-rollover.md)
"""

from __future__ import annotations

import collections
import dataclasses
import datetime as dt
import json
import pathlib
import tempfile
import typing

import pydantic

import peri_scribe.durable_file
import peri_scribe.fires.activity
import peri_scribe.fires.sources
import peri_scribe.geo.measurements
import peri_scribe.geo.package
import peri_scribe.geo.reading
import peri_scribe.models
import peri_scribe.paths
import peri_scribe.perimeters.history_attributes
import peri_scribe.season
import peri_scribe.sources.authentication
import peri_scribe.sources.feed_state
import peri_scribe.sources.feeds
import spatial_data.layers
import spatial_data.product_cache
from measurement_units import units


if typing.TYPE_CHECKING:
    import geopandas

activity = peri_scribe.fires.activity
attributes = peri_scribe.perimeters.history_attributes
NAMESPACE = "year-evidence-v1"


class Sample(pydantic.BaseModel):
    """A compact projection keeps the annual decision independent of cache strategy."""

    model_config = pydantic.ConfigDict(frozen=True, allow_inf_nan=False)
    observed: pydantic.AwareDatetime | None
    discovery: pydantic.AwareDatetime | None
    reported: float | None
    mapped: float | None


SAMPLES = pydantic.TypeAdapter(tuple[Sample, ...])


def sample(row: peri_scribe.geo.package.FireRowRecord) -> Sample:
    """Keep acres in separate agency-report and perimeter streams.

    Args:
        row: One parsed fire record with its original feed fields.

    Returns:
        The dated evidence for one raw source observation.
    """
    mapped = attributes.float_attribute(
        row.attributes,
        "area_acres",
        "poly_GISAcres",
        "poly_Acres_AutoCalc",
    )
    geometry = row.record.geometry
    if (
        mapped is None
        and geometry is not None
        and geometry.geom_type
        in {
            "Polygon",
            "MultiPolygon",
        }
    ):
        mapped = peri_scribe.geo.measurements.area(geometry).m_as("acres")
    return Sample(
        observed=row.record.observed_at,
        discovery=attributes.datetime_attribute(
            row.attributes,
            "FireDiscoveryDate",
            "attr_FireDiscoveryDateTime",
            "FireDiscoveryDateTime",
        ),
        reported=attributes.float_attribute(
            row.attributes,
            "IncidentSize",
            "attr_IncidentSize",
        ),
        mapped=mapped,
    )


def boundary(directory: pathlib.Path) -> dt.datetime:
    """Locate January 1 in the configured calendar.

    Args:
        directory: Selected annual dataset.

    Returns:
        The instant expressed in UTC for elapsed-time comparisons.
    """
    return dt.datetime(
        int(directory.name),
        1,
        1,
        tzinfo=peri_scribe.paths.PACIFIC,
    ).astimezone(dt.UTC)


def crosses(
    before: activity.AreaObservation,
    after: activity.AreaObservation,
    start: dt.datetime,
) -> bool:
    """Compare a January observation with the last acreage before midnight.

    Args:
        before: Final December area on one measurement basis.
        after: January observation on the same basis.
        start: Pacific midnight in UTC.

    Returns:
        Whether the bounded comparison clears a material growth threshold.
    """
    if not (
        start - activity.LONG_WINDOW
        <= before.time
        < start
        <= after.time
        < start + activity.LONG_WINDOW
    ):
        return False
    growth = after.area - before.area
    return bool(
        growth > activity.MINIMUM_GROWTH
        and (
            (
                after.time < start + activity.SHORT_WINDOW
                and growth > before.area * activity.SHORT_GROWTH_FRACTION
            )
            or growth > activity.LONG_AREA_GROWTH
            or growth > before.area * activity.LONG_GROWTH_FRACTION
        ),
    )


def december_baseline(
    values: list[activity.AreaObservation],
    start: dt.datetime,
    *,
    recent: bool,
) -> activity.AreaObservation | None:
    """Require December activity without giving a dormant fire an initial grace period.

    Args:
        values: Positive acreage observations from a single stream.
        start: Pacific midnight in UTC.
        recent: Discovery or first observation fell in the final week.

    Returns:
        The last comparable acreage from the final week, when available.
    """
    reference = start - dt.timedelta(microseconds=1)
    past = activity.visible_observations(values, reference)
    if not past:
        return None
    last = past[-1]
    if last.time < start - activity.LONG_WINDOW:
        return None
    if not recent and (
        activity.growth_window(
            past,
            reference,
            activity.SHORT_WINDOW,
        ).baseline_area
        is None
        or not activity.stream_active(past, reference)
    ):
        return None
    return last


def eligible(
    samples: list[Sample],
    start: dt.datetime,
    *,
    known: bool,
    candidate: bool = False,
) -> bool:
    """Apply the discovery policy to a complete resolved group.

    Args:
        samples: Observations for a single resolved fire.
        start: Pacific midnight starting this dataset, expressed in UTC.
        known: An identifier appeared in the earlier dataset.
        candidate: Stage a December baseline while waiting for January observations.

    Returns:
        Whether to retain the group for comparison or include it in the annual outputs.
    """
    times = [row.observed for row in samples if row.observed is not None]
    earliest = min(times, default=None)
    discoveries = [row for row in samples if row.discovery is not None]
    discovered = (
        max(
            reversed(discoveries),
            key=lambda row: row.observed or peri_scribe.models.EARLIEST_DATETIME,
        ).discovery
        if discoveries
        else None
    )
    if discovered is not None and discovered >= start:
        return discovered.astimezone(peri_scribe.paths.PACIFIC).year == start.year
    if discovered is None and not known and (earliest is None or earliest >= start):
        return (
            earliest is None
            or earliest.astimezone(peri_scribe.paths.PACIFIC).year == start.year
        )
    first = discovered or earliest
    if first is None:
        return False
    recent = start - activity.LONG_WINDOW <= first < start
    for stream in ("reported", "mapped"):
        values = [
            activity.AreaObservation(time=row.observed, area=value * units.acres)
            for row in samples
            if row.observed is not None
            and (value := getattr(row, stream)) is not None
            and value > 0
        ]
        last = december_baseline(values, start, recent=recent)
        if last is not None and (
            candidate or any(crosses(last, value, start) for value in values)
        ):
            return True
    return False


def evidence(paths: tuple[pathlib.Path, ...]) -> list[Sample]:
    """Load each feed's missing projections together to avoid repeated cache scans.

    Args:
        paths: Distinct snapshots in the order used for grouping.

    Returns:
        Compact samples in the same order as the authenticated snapshot rows.
    """
    cached: dict[pathlib.Path, tuple[Sample, ...]] = {}
    missing = {}
    for path in paths:
        key = peri_scribe.sources.authentication.file_digest(path)
        data = spatial_data.product_cache.get(NAMESPACE, key)
        if data is None:
            missing[path] = key
        else:
            cached[path] = SAMPLES.validate_json(data)
    for path, batch in peri_scribe.geo.reading.read_geopackages_cached(
        tuple(missing),
    ).items():
        result = tuple(map(sample, batch.rows))
        spatial_data.product_cache.put(
            NAMESPACE,
            missing[path],
            SAMPLES.dump_json(result),
        )
        cached[path] = result
    return [row for path in paths for row in cached[path]]


def select(
    directory: pathlib.Path,
    groups: peri_scribe.fires.sources.FireRecordGroups,
) -> peri_scribe.fires.sources.FireRecordGroups:
    """Apply one policy after identity resolution for both geography paths and index.

    Args:
        directory: Selected annual dataset.
        groups: Full source partition before annual filtering.

    Returns:
        The selected partition, retaining original source indices and provenance.

    Raises:
        ValueError: Annual evidence does not align with source observations.
    """
    state = peri_scribe.season.read(directory)
    if state is None:
        return groups
    known = (
        set(json.loads((directory / "previous_ids.json").read_text()))
        if state.inherited
        else set()
    )
    start = boundary(directory)
    samples = evidence(tuple(dict.fromkeys(groups.record_paths)))
    if len(samples) != len(groups.records):
        message = "Annual evidence and grouped observations disagree"
        raise ValueError(message)
    selected = [
        (fire, group)
        for fire, group in zip(groups.fires, groups.groups, strict=True)
        if eligible(
            [samples[i] for i in group],
            start,
            known=any(
                not known.isdisjoint(groups.records[i].identifiers) for i in group
            ),
        )
    ]
    return dataclasses.replace(
        groups,
        fires=tuple(fire for fire, _ in selected),
        groups=tuple(group for _, group in selected),
    )


def publish_frame(path: pathlib.Path, name: str, frame: geopandas.GeoDataFrame) -> None:
    """Seed one comparison layer without exposing an incomplete GeoPackage.

    Args:
        path: Annual feed baseline.
        name: Original layer name.
        frame: Latest row per source object.
    """
    publish_layers(path, [spatial_data.layers.LayerData(name=name, dataframe=frame)])


def publish_layers(
    path: pathlib.Path,
    layers: list[spatial_data.layers.LayerData],
) -> None:
    """Keep interrupted seed writes outside snapshot discovery.

    Args:
        path: Destination for one sealed comparison or history file.
        layers: Relevant observations in original feed order.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        temporary = pathlib.Path(staging) / "seed.gpkg"
        spatial_data.layers.write_geopackage(temporary, layers)
        temporary.replace(path)


def seed(previous: pathlib.Path, directory: pathlib.Path) -> None:
    """Transfer comparison state and the evidence needed to evaluate the boundary.

    Baselines live outside the snapshot namespace. Only fires with observations near
    or beyond the boundary need their preceding histories available for comparison.

    Args:
        previous: Leased previous year with its complete source history.
        directory: New dataset whose seed is still unpublished.
    """
    source = previous / "sources"
    destination = directory / "sources"
    for feed in peri_scribe.sources.feeds.FEEDS:
        frame = peri_scribe.sources.feed_state.read_current_features(
            source / feed.name,
            feed,
        )
        if frame is not None:
            publish_frame(destination / feed.name / "baseline.gpkg", feed.name, frame)
    read = peri_scribe.fires.sources.read_fire_sources(source)
    groups = peri_scribe.fires.sources.group_fire_sources(read)
    start = boundary(directory)
    identities = previous / "previous_ids.json"
    prior: set[str] = (
        set(json.loads(identities.read_text())) if identities.exists() else set()
    )
    selected: dict[pathlib.Path, dict[str, set[int | None]]] = collections.defaultdict(
        dict,
    )
    for group in groups.groups:
        rows = [read.rows[i] for i in group]
        times = [row.record.observed_at for row in rows if row.record.observed_at]
        if not times or min(times) < start:
            for row in rows:
                prior.update(row.record.identifiers)
        if (
            times
            and max(times) >= start - activity.LONG_WINDOW
            and eligible(
                list(map(sample, rows)),
                start,
                known=min(times) < start,
                candidate=True,
            )
        ):
            for i in group:
                row = read.rows[i]
                selected[read.paths[i]].setdefault(row.source_name, set()).add(
                    row.object_id,
                )
    for path, identifiers in selected.items():
        layers = [
            spatial_data.layers.LayerData(
                name=feed.name,
                dataframe=frame[
                    frame[peri_scribe.models.OBJECT_ID_COLUMN_NAME].isin(
                        identifiers[feed.name],
                    )
                ],
            )
            for feed, frame in peri_scribe.geo.package.layers_by_feed(path)
            if feed.name in identifiers
        ]
        publish_layers(destination / "000-history" / path.relative_to(source), layers)
    peri_scribe.durable_file.at(directory / "previous_ids.json").replace_text(
        json.dumps(sorted(prior)),
    )
