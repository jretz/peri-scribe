"""Annual datasets share logs while preserving independent inputs and outputs."""

import contextlib
import datetime as dt
import pathlib
import unittest.mock

import click.testing
import pytest
import time_machine

import peri_scribe.fires.generation
import peri_scribe.kml.persistence
import peri_scribe.main
import peri_scribe.monitor.session
import peri_scribe.paths
import peri_scribe.pipeline
import peri_scribe.pipeline_state
import peri_scribe.season
import peri_scribe.sources.fetch_control
import peri_scribe.sources.rollover
import peri_scribe.supervision
import peri_scribe.upload


@time_machine.travel("2027-01-01T07:59:59Z", tick=False)
def test_run_pins_the_year_and_holds_the_writer_through_upload(
    runner: click.testing.CliRunner,
    tmp_path: pathlib.Path,
) -> None:
    directory = tmp_path / "2026"
    with (
        unittest.mock.patch.object(peri_scribe.supervision, "dispatch") as dispatch,
        unittest.mock.patch.object(peri_scribe.upload, "publish") as publish,
    ):
        result = runner.invoke(
            peri_scribe.main.cli,
            ["--data-dir", str(tmp_path), "run", "--publish"],
        )
    assert result.exit_code == 0, result.exception
    request, descriptor = dispatch.call_args.args
    assert request.year_directory == directory
    publish.assert_called_once_with(directory, descriptor)
    assert peri_scribe.season.read(directory) == peri_scribe.season.Season()
    assert (tmp_path / "logs" / "2026-12.jsonl").exists()
    (directory / "finalized").touch()
    with unittest.mock.patch.object(peri_scribe.supervision, "dispatch") as dispatch:
        result = runner.invoke(
            peri_scribe.main.cli,
            ["--data-dir", str(tmp_path), "run"],
        )
    assert result.exit_code == 0
    dispatch.assert_not_called()


@pytest.mark.parametrize(
    "options",
    [
        ["--offline", "2027", "--publish"],
        ["--offline", "2027", "--only", "fetch"],
        ["--offline", "2027", "--from", "fetch"],
        ["--offline", "2027"],
        ["--publish", "--only", "kmz"],
    ],
)
def test_run_rejects_unsafe_selections(
    tmp_path: pathlib.Path,
    runner: click.testing.CliRunner,
    options: list[str],
) -> None:
    result = runner.invoke(
        peri_scribe.main.cli,
        ["--data-dir", str(tmp_path), "run", *options],
    )
    assert result.exit_code == click.UsageError.exit_code
    assert not (tmp_path / "2027").exists()


def test_run_offline_preserves_live_work_and_uses_collection_clock(
    tmp_path: pathlib.Path,
    runner: click.testing.CliRunner,
) -> None:
    year = tmp_path / "2025"
    year.mkdir()
    command = [
        "--data-dir",
        str(tmp_path),
        "run",
        "--offline",
        "2025",
        "--only",
        "reports",
    ]
    peri_scribe.season.collected(year)
    assert peri_scribe.season.read(year) is None
    peri_scribe.season.initialize(year, None)
    failed = runner.invoke(peri_scribe.main.cli, command)
    assert "No successful collection" in failed.output
    instant = dt.datetime(2025, 12, 31, 22, tzinfo=dt.UTC)
    with time_machine.travel(instant, tick=False):
        peri_scribe.season.collected(year)
    before = peri_scribe.pipeline_state.read_state(year)
    with unittest.mock.patch.object(
        peri_scribe.pipeline,
        "run_pipeline_stage",
    ) as stage:
        result = runner.invoke(peri_scribe.main.cli, command)
    assert result.exit_code == 0, result.exception
    stage.assert_called_once()
    assert peri_scribe.season.offline_time(year) == instant
    assert peri_scribe.pipeline_state.read_state(year) == before
    assert not peri_scribe.paths.OFFLINE.get()


def test_initialize_seeds_once_even_after_a_failed_fetch(
    tmp_path: pathlib.Path,
) -> None:
    previous, current = tmp_path / "2026", tmp_path / "2027"
    source = previous / "sources"
    source.mkdir(parents=True)
    buildings = source / "buildings.sqlite"
    buildings.write_bytes(b"static")
    evacuation = source / "evacuations.gpkg"
    evacuation.write_bytes(b"dynamic")
    with unittest.mock.patch.object(peri_scribe.sources.rollover, "seed") as seed:
        peri_scribe.season.initialize(current, previous)
        inherited = current / "sources" / buildings.name
        assert inherited.samefile(buildings)
        assert not (current / "sources" / evacuation.name).samefile(evacuation)
        inherited.unlink()
        inherited.write_bytes(b"refresh")
        assert buildings.read_bytes() == b"static"
        fetch = unittest.mock.Mock(
            side_effect=[OSError, unittest.mock.sentinel.results],
        )
        for attempt in range(2):
            peri_scribe.season.initialize(current, previous)
            try:
                peri_scribe.sources.fetch_control.collect_fire_sources(
                    current,
                    full_fetch_interval=dt.timedelta(days=1),
                    fetch=fetch,
                    prepare=unittest.mock.Mock(),
                )
            except OSError:
                assert attempt == 0
            assert fetch.call_args.kwargs["full"] is False
        seed.assert_called_once_with(previous, current)
        assert inherited.read_bytes() == b"refresh"
        assert peri_scribe.season.read(current) == peri_scribe.season.Season(
            inherited=True,
        )


def test_leases_release_both_years_on_contention_and_failure(
    tmp_path: pathlib.Path,
) -> None:
    previous, current = tmp_path / "2026", tmp_path / "2027"
    with (
        peri_scribe.pipeline_state.run_lease(previous),
        peri_scribe.season.leases(current, live=True) as busy,
    ):
        assert busy is None
    with (
        peri_scribe.pipeline_state.run_lease(current),
        peri_scribe.season.leases(current, live=True) as busy,
    ):
        assert busy is None
    error = OSError("interrupted")
    with (
        pytest.raises(OSError, match="interrupted"),
        peri_scribe.season.leases(current, live=True),
    ):
        raise error
    with peri_scribe.season.leases(current, live=True) as owned:
        assert owned is not None
        assert owned[1] == previous


def test_prepare_retries_failed_archive_upload_without_rebuilding_or_overwriting_viewer(
    tmp_path: pathlib.Path,
) -> None:
    previous, current = tmp_path / "2026", tmp_path / "2027"
    previous.mkdir()
    peri_scribe.season.initialize(previous, None)
    peri_scribe.season.collected(previous)
    with (
        unittest.mock.patch.object(
            peri_scribe.pipeline,
            "run_selected_stages",
        ) as stages,
        unittest.mock.patch.object(peri_scribe.sources.rollover, "seed") as seed,
        unittest.mock.patch.object(
            peri_scribe.upload,
            "publish",
            side_effect=[OSError, None],
        ) as publish,
    ):
        for _ in range(2):
            with peri_scribe.season.leases(current, live=True) as leased:
                assert leased is not None
                _, earlier, descriptor = leased
                peri_scribe.season.prepare(current, earlier, descriptor, publish=True)
                assert (previous / "finalized").is_file()
                publish.assert_called_with(previous, descriptor, annual_only=True)
        stages.assert_called_once()
        seed.assert_called_once_with(previous, current)
        assert (previous / "closed").exists()
        with peri_scribe.season.leases(current, live=True) as leased:
            assert leased is not None
            assert leased[1:] == (None, None)


def test_finish_reuses_a_complete_local_archive(tmp_path: pathlib.Path) -> None:
    year = tmp_path / "2026"
    kmz = peri_scribe.paths.kmz_path(year)
    kmz.parent.mkdir(parents=True)
    kmz.touch()
    with unittest.mock.patch.object(
        peri_scribe.pipeline,
        "run_selected_stages",
    ) as stages:
        peri_scribe.season.finish(year, 1, publish=False)
    stages.assert_not_called()
    assert (year / "finalized").exists()
    assert not (year / "closed").exists()


@pytest.mark.asyncio
async def test_monitor_switches_reports_at_pacific_midnight(
    tmp_path: pathlib.Path,
) -> None:
    old, new = tmp_path / "2026", tmp_path / "2027"
    with time_machine.travel("2027-01-01T07:59:59Z", tick=False) as clock:
        session = peri_scribe.monitor.session.MonitorSession(
            old,
            peri_scribe.paths.markdown_report_path(old),
        )
        try:
            await session.start(observe=False)
            clock.shift(1)
            await session.request(peri_scribe.monitor.session.AdvanceClock())
            assert session.kmz_path == peri_scribe.paths.kmz_path(new)
            assert session.report_path == peri_scribe.paths.markdown_report_path(new)
        finally:
            await session.close()


def test_source_key_recognizes_annual_inputs_but_ignores_clock_ticks(
    tmp_path: pathlib.Path,
) -> None:
    year = tmp_path / "2027"
    year.mkdir()
    untouched = peri_scribe.fires.generation.source_key(year)
    peri_scribe.season.save(year, peri_scribe.season.Season())
    fresh = peri_scribe.fires.generation.source_key(year)
    assert fresh != untouched
    peri_scribe.season.save(year, peri_scribe.season.Season(inherited=True))
    ids = year / "previous_ids.json"
    ids.write_text("[]")
    inherited = peri_scribe.fires.generation.source_key(year)
    assert inherited != fresh
    peri_scribe.season.collected(year)
    assert peri_scribe.fires.generation.source_key(year) == inherited
    ids.write_text('["old"]')
    assert peri_scribe.fires.generation.source_key(year) != inherited


def test_publish_offline_only_writes_the_requested_map(tmp_path: pathlib.Path) -> None:
    output = tmp_path / "map.kmz"
    prepare, viewer = unittest.mock.Mock(), unittest.mock.Mock()
    with peri_scribe.paths.OFFLINE.set(True):
        assert (
            peri_scribe.kml.persistence.publish(
                tmp_path,
                output,
                write_document=unittest.mock.Mock(return_value=unittest.mock.Mock()),
                images={},
                checkpoint=None,
                prepare=prepare,
                write_viewer=viewer,
                archive_phase=contextlib.nullcontext,
            )
            == output
        )
    assert output.is_file()
    prepare.assert_not_called()
    viewer.assert_not_called()


def test_publish_previous_sends_only_its_annual_map(tmp_path: pathlib.Path) -> None:
    year = tmp_path / "2026"
    with unittest.mock.patch.object(peri_scribe.upload, "upload_file") as copy:
        peri_scribe.upload.publish(year, 1, annual_only=True)
        copy.assert_awaited_once_with(peri_scribe.paths.kmz_path(year), 1)


@time_machine.travel("2026-12-31T23:59:00-08:00", tick=False)
def test_closed_year_rejects_late_validation_and_upload(
    tmp_path: pathlib.Path,
    runner: click.testing.CliRunner,
) -> None:
    year = tmp_path / "2026"
    year.mkdir()
    (year / "finalized").touch()
    with (
        unittest.mock.patch.object(
            peri_scribe.pipeline,
            "validate_locked_sources",
        ) as validate,
        unittest.mock.patch.object(peri_scribe.upload, "publish") as publish,
    ):
        for command in ("sync-kmz", "validate-sources"):
            result = runner.invoke(
                peri_scribe.main.cli,
                ["--data-dir", str(tmp_path), command],
            )
            assert result.exit_code == 0
        validate.assert_not_called()
        publish.assert_not_called()


@pytest.mark.asyncio
async def test_monitor_keeps_an_explicit_archive_fixed(tmp_path: pathlib.Path) -> None:
    archive = tmp_path / "2001"
    session = peri_scribe.monitor.session.MonitorSession(
        archive,
        peri_scribe.paths.markdown_report_path(archive),
    )
    try:
        await session.start(observe=False)
        assert session.year_directory == archive
    finally:
        await session.close()
