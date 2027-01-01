"""Only a successful upload resolves an upload failure in the monitor."""

from __future__ import annotations

import contextlib
import os
import pathlib
import shlex
import signal
import tomllib
import typing

import pytest
import time_machine

import peri_scribe.main
import peri_scribe.monitor.status
import peri_scribe.monitor.storage
import peri_scribe.upload
import tests.helpers.factories.peri_scribe.monitor.status


if typing.TYPE_CHECKING:
    import click.testing


@pytest.mark.parametrize("installed", [True, False])
@time_machine.travel(tests.helpers.factories.peri_scribe.monitor.status.NOW, tick=False)
def test_sync_kmz_reports_upload_failure_until_sync_succeeds(
    runner: click.testing.CliRunner,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    installed: bool,
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    year = tmp_path / "data" / "2026"
    (year / "maps").mkdir(parents=True)
    executable = tmp_path / "rclone"
    if installed:
        executable.write_text(
            "#!/bin/sh\necho 'Missing PeriScribe configuration' >&2\nexit 7\n",
        )
        executable.chmod(0o700)
    # Exercise the production arguments. An upload outside the CLI would leave the
    # monitor unaware of failures even if the CLI itself logged them correctly.
    project = pathlib.Path(__file__).resolve().parents[4]
    tasks = tomllib.loads((project / ".mise/tasks/production.toml").read_text())
    assert "--publish" in tasks["run-production"]["run"][-1]
    invocation = shlex.split(tasks["sync-kmz"]["run"])
    command = invocation[invocation.index("peri_scribe") + 1 :]
    failure = runner.invoke(peri_scribe.main.cli, command)
    assert failure.exit_code == (7 if installed else 1)
    diagnostic = "Missing PeriScribe configuration" if installed else "rclone"
    assert diagnostic in failure.stderr
    with contextlib.closing(
        peri_scribe.monitor.storage.Follower(year.parent / "logs"),
    ) as logs:
        records = logs.poll().records
        assert [entry["event"] for entry in records if entry["level"] == "error"] == [
            "Finished phase",
            "Finished command",
        ]
        failed = tests.helpers.factories.peri_scribe.monitor.status.view(*records)
        assert failed.recent[0].text == "sync-kmz · failed"
        assert "upload-maps" in failed.metrics[-1].text
        (group,) = failed.exceptions
        assert group.path == "upload-maps"
        assert group.occurrences == 1
        assert diagnostic in group.description

        build = tests.helpers.factories.peri_scribe.monitor.status.finished("kmz")
        local = tests.helpers.factories.peri_scribe.monitor.status.view(*records, build)
        assert local.overview.health == peri_scribe.monitor.status.Health.BAD
        assert local.exceptions[0].health == peri_scribe.monitor.status.Health.BAD

        executable.write_text("#!/bin/sh\nexit 0\n")
        executable.chmod(0o700)
        success = runner.invoke(peri_scribe.main.cli, command)
        assert success.exit_code == 0, success.output
        recovered = tests.helpers.factories.peri_scribe.monitor.status.view(
            *records,
            build,
            *logs.poll().records,
        )
        assert recovered.exceptions[0].outcome == "Recovered"
        assert recovered.metrics[-1].health == peri_scribe.monitor.status.Health.GOOD


@time_machine.travel("2026-12-31T23:59:00-08:00", tick=False)
def test_sync_kmz_copies_only_named_files_and_preserves_warnings(
    runner: click.testing.CliRunner,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    year = tmp_path / "fire data" / "2026"
    (year / "maps").mkdir(parents=True)
    executable = tmp_path / "rclone"
    executable.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$@" >> arguments\necho "rclone notice" >&2\n',
    )
    executable.chmod(0o700)
    result = runner.invoke(
        peri_scribe.main.cli,
        ["--data-dir", str(year.parent), "sync-kmz"],
    )
    assert result.exit_code == 0, result.output
    assert "rclone notice" in result.stderr
    assert (tmp_path / "arguments").read_text().splitlines() == [
        argument
        for name in ("PeriScribe Fires 2026.kmz", "updates.html", "updates.json")
        for argument in (
            "copyto",
            str(year / "maps" / name),
            f"PeriScribe:peri-scribe/{name}",
            "--no-update-modtime",
            "--log-format",
            "",
        )
    ]


@time_machine.travel("2027-01-01T00:10:00-08:00", tick=False)
def test_sync_kmz_leaves_unchanged_viewer_timestamp_alone_at_rollover(
    runner: click.testing.CliRunner,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Use rclone's local backend so we can observe timestamp changes without S3.
    destination = tmp_path / "published"
    destination.mkdir()
    monkeypatch.setattr(peri_scribe.upload, "DESTINATION", str(destination))
    monkeypatch.setenv("RCLONE_CONFIG", os.devnull)
    maps = tmp_path / "data" / "2027" / "maps"
    maps.mkdir(parents=True)
    (maps / "PeriScribe Fires 2027.kmz").write_bytes(b"map")
    (maps / "updates.html").write_text("viewer")
    (maps / "updates.json").write_text("[2027]")
    viewer = destination / "updates.html"
    viewer.write_text("viewer")
    updates = destination / "updates.json"
    updates.write_text("[2026]")
    published_time = 1_700_000_000
    for path in (viewer, updates):
        os.utime(path, (published_time, published_time))

    result = runner.invoke(peri_scribe.main.cli, ["sync-kmz"])

    assert result.exit_code == 0, result.output
    assert viewer.stat().st_mtime == published_time
    assert updates.read_text() == "[2027]"


def test_upload_failed_preserves_signal_exit_status_without_stderr() -> None:
    failure = peri_scribe.upload.UploadFailed(-signal.SIGTERM, b"")
    assert failure.exit_code == 128 + signal.SIGTERM
