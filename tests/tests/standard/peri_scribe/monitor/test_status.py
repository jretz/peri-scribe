"""Health classifications preserve evidence and freshness policy."""

import dataclasses
import datetime as dt
import os
import pathlib

import pytest

import peri_scribe.monitor.history
import peri_scribe.monitor.model
import peri_scribe.monitor.status
import peri_scribe.phases
import tests.helpers.doubles.errors
import tests.helpers.factories.peri_scribe.monitor.status


@pytest.mark.parametrize(
    ("elapsed", "expected"),
    [
        (dt.timedelta(), peri_scribe.monitor.status.Health.GOOD),
        (
            dt.timedelta(hours=5) - dt.timedelta(microseconds=1),
            peri_scribe.monitor.status.Health.GOOD,
        ),
        (dt.timedelta(hours=5), peri_scribe.monitor.status.Health.WARNING),
        (dt.timedelta(hours=6), peri_scribe.monitor.status.Health.WARNING),
        (
            dt.timedelta(hours=6, microseconds=1),
            peri_scribe.monitor.status.Health.BAD,
        ),
    ],
)
def test_output_metric_colors_exact_freshness_boundaries(
    elapsed: dt.timedelta,
    expected: peri_scribe.monitor.status.Health,
) -> None:
    now = tests.helpers.factories.peri_scribe.monitor.status.NOW
    output = peri_scribe.monitor.status.Output(modified=now - elapsed)
    metric = peri_scribe.monitor.status.output_metric("kmz", output, (), now)
    assert metric.health == expected


@pytest.mark.parametrize("phase", ["kmz", "reports"])
def test_output_metric_starting_a_build_does_not_renew_freshness(phase: str) -> None:
    now = tests.helpers.factories.peri_scribe.monitor.status.NOW
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        tests.helpers.factories.peri_scribe.monitor.status.finished(
            phase,
            when=now - dt.timedelta(hours=7),
        ),
        tests.helpers.factories.peri_scribe.monitor.status.record(
            "Starting phase",
            phase=phase,
            run_id="new",
        ),
    )
    metric = peri_scribe.monitor.status.output_metric(
        phase,
        peri_scribe.monitor.status.Output(modified=now),
        peri_scribe.monitor.status.evidence(history),
        now,
    )
    assert metric.health == peri_scribe.monitor.status.Health.BAD
    assert metric.target is not None
    assert metric.target.run == "run-1"


@pytest.mark.parametrize(
    "output",
    [
        peri_scribe.monitor.status.Output(),
        peri_scribe.monitor.status.Output(
            modified=tests.helpers.factories.peri_scribe.monitor.status.NOW
            + dt.timedelta(hours=1),
        ),
    ],
)
def test_output_metric_unknown_or_future_time_is_not_healthy(
    output: peri_scribe.monitor.status.Output,
) -> None:
    assert (
        peri_scribe.monitor.status.output_metric(
            "reports",
            output,
            (),
            tests.helpers.factories.peri_scribe.monitor.status.NOW,
        ).health
        == peri_scribe.monitor.status.Health.WARNING
    )


@pytest.mark.parametrize(
    ("missing", "expected"),
    [
        (True, peri_scribe.monitor.status.Health.BAD),
        (False, peri_scribe.monitor.status.Health.WARNING),
    ],
)
def test_output_metric_unavailable_artifact_overrides_build_history(
    *,
    missing: bool,
    expected: peri_scribe.monitor.status.Health,
) -> None:
    assert (
        peri_scribe.monitor.status.output_metric(
            "kmz",
            peri_scribe.monitor.status.Output(error="unavailable", missing=missing),
            (),
            tests.helpers.factories.peri_scribe.monitor.status.NOW,
        ).health
        == expected
    )


def test_read_output_uses_actual_modification_time(tmp_path: pathlib.Path) -> None:
    path = tmp_path / "map.kmz"
    path.write_bytes(b"map")
    os.utime(path, (1000000000, 1000000000))
    assert peri_scribe.monitor.status.read_output(
        path,
    ).modified == dt.datetime.fromtimestamp(1000000000, dt.UTC)


@pytest.mark.parametrize("kind", ["missing", "empty", "directory"])
def test_read_output_unusable_artifacts_are_missing(
    tmp_path: pathlib.Path,
    kind: str,
) -> None:
    path = tmp_path / "artifact"
    if kind == "empty":
        path.touch()
    elif kind == "directory":
        path.mkdir()
    assert peri_scribe.monitor.status.read_output(path).missing


def test_read_output_read_errors_remain_unknown(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        pathlib.Path,
        "stat",
        tests.helpers.doubles.errors.raising_stub(PermissionError("denied")),
    )
    output = peri_scribe.monitor.status.read_output(tmp_path)
    assert not output.missing
    assert "denied" in output.error


@pytest.mark.parametrize(
    ("content", "pending", "error"),
    [
        (None, (), False),
        ('{"version":1,"remaining":["kmz","reports"]}', ("kmz", "reports"), False),
        ("broken", (), True),
    ],
)
def test_read_files_reports_pending_work_without_writing(
    tmp_path: pathlib.Path,
    content: str | None,
    pending: tuple[str, ...],
    *,
    error: bool,
) -> None:
    if content is not None:
        (tmp_path / "run_state.json").write_text(content)
    files = peri_scribe.monitor.status.read_files(
        tmp_path,
        tmp_path / "map.kmz",
        tmp_path / "report.md",
    )
    assert files.pending == pending
    assert bool(files.error) == error
    assert {path.name for path in tmp_path.iterdir()} == (
        {"run_state.json"} if content is not None else set()
    )


def test_failure_metric_source_check_cannot_resolve_report_failure() -> None:
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        *tests.helpers.factories.peri_scribe.monitor.status.failed_run(),
        tests.helpers.factories.peri_scribe.monitor.status.finished(
            "fetch",
            run_id="later",
        ),
    )
    assert (
        peri_scribe.monitor.status.failure_metric(
            peri_scribe.monitor.status.evidence(history),
        ).health
        == peri_scribe.monitor.status.Health.BAD
    )


def test_failure_metric_matching_stage_completion_proves_recovery() -> None:
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        *tests.helpers.factories.peri_scribe.monitor.status.failed_run(),
        tests.helpers.factories.peri_scribe.monitor.status.finished(
            "reports",
            run_id="later",
        ),
    )
    metric = peri_scribe.monitor.status.failure_metric(
        peri_scribe.monitor.status.evidence(history),
    )
    assert metric.health == peri_scribe.monitor.status.Health.GOOD
    assert metric.recovered is not None
    assert metric.target is not None
    assert metric.target.run == "failed"


@pytest.mark.parametrize("retry", ["kmz", "upload-maps"])
def test_project_nested_publish_requires_successful_upload(retry: str) -> None:
    scenarios = tests.helpers.factories.peri_scribe.monitor.status
    records = scenarios.failed_publish()
    records.insert(
        -1,
        scenarios.finished("fetch", run_id="concurrent") | {"process_id": 9},
    )
    history = scenarios.history(*records, scenarios.finished(retry, run_id="retry"))
    status = peri_scribe.monitor.status.project(
        history,
        scenarios.files(),
        scenarios.NOW,
    )
    failure = status.metrics[-1]
    assert isinstance(failure, peri_scribe.monitor.status.FailureMetric)
    assert failure.finished
    assert failure.finished.run == "parent"
    assert failure.target
    assert failure.target.run == "child"
    (group,) = status.exceptions
    assert group.occurrences == 1
    assert group.latest == failure.target
    assert group.health == failure.health
    if retry == "upload-maps":
        assert failure.recovered
        assert failure.recovered.run == "retry"
        assert group.outcome == peri_scribe.monitor.status.RecoveryState.RECOVERED
    else:
        assert failure.recovered is None
        assert group.outcome == peri_scribe.monitor.status.RecoveryState.FAILED


@pytest.mark.parametrize(
    ("index", "changes"),
    [
        (0, {"run_id": "other"}),
        (1, {"command": "close-year"}),
        (3, {"process_id": 18}),
        (4, {"dataset_year": "2026"}),
        (4, {"run_id": "other"}),
        (4, {"status": "completed"}),
        (5, {"exception": "Independent failure"}),
        (5, {"process_id": None}),
    ],
)
def test_failure_metric_requires_evidence_of_nested_upload(
    index: int,
    changes: dict[str, object],
) -> None:
    scenarios = tests.helpers.factories.peri_scribe.monitor.status
    records = scenarios.failed_publish()
    records[index].update(changes)
    history = scenarios.history(*records, scenarios.finished("upload-maps"))
    observations = peri_scribe.monitor.status.evidence(history)
    failure = peri_scribe.monitor.status.failure_metric(observations)
    assert failure.target
    assert failure.target.run == "parent"
    assert failure.recovered is None
    groups = peri_scribe.monitor.status.exception_groups(
        history,
        observations,
        scenarios.NOW,
    )
    assert any(group.latest == failure.target for group in groups)


@pytest.mark.parametrize("supervised", [True, False])
def test_exception_groups_only_suppress_exit_from_failed_child(
    *,
    supervised: bool,
) -> None:
    scenarios = tests.helpers.factories.peri_scribe.monitor.status
    records = scenarios.failed_run(phase="fetch.convert-features")
    frame = "run_child" if supervised else "other"
    records[-1]["exception"] = (
        f'  File "supervision.py", line 380, in {frame}\nSystemExit: 1'
    )
    history = scenarios.history(*records, scenarios.finished("fetch"))
    groups = peri_scribe.monitor.status.exception_groups(
        history,
        peri_scribe.monitor.status.evidence(history),
        scenarios.NOW,
    )
    assert len(groups) == (1 if supervised else 2)
    assert sum(
        group.health == peri_scribe.monitor.status.Health.BAD for group in groups
    ) == (0 if supervised else 1)


def test_exception_groups_count_one_propagated_failure() -> None:
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        *tests.helpers.factories.peri_scribe.monitor.status.failed_run(),
    )
    groups = peri_scribe.monitor.status.exception_groups(
        history,
        peri_scribe.monitor.status.evidence(history),
        tests.helpers.factories.peri_scribe.monitor.status.NOW,
    )
    assert len(groups) == 1
    assert groups[0].occurrences == 1
    assert groups[0].path == (
        peri_scribe.phases.Segment(phase="reports"),
        peri_scribe.phases.Segment(phase="prepare-fire-histories"),
    )
    assert groups[0].health == peri_scribe.monitor.status.Health.BAD


def test_exception_groups_count_retries_and_affected_runs() -> None:
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        *(
            tests.helpers.factories.peri_scribe.monitor.status.record(
                "Retrying",
                phase="fetch.query-features",
                exception="TimeoutError: timed out",
                run_id=identifier,
            )
            for identifier in ("first", "first", "second")
        ),
        tests.helpers.factories.peri_scribe.monitor.status.finished(
            "fetch",
            run_id="second",
        ),
    )
    groups = peri_scribe.monitor.status.exception_groups(
        history,
        peri_scribe.monitor.status.evidence(history),
        tests.helpers.factories.peri_scribe.monitor.status.NOW,
    )
    expected_occurrences = 3
    assert groups[0].occurrences == expected_occurrences
    assert groups[0].runs == {"first", "second"}
    assert groups[0].latest.run == "second"
    assert groups[0].outcome == peri_scribe.monitor.status.RecoveryState.RECOVERED


def test_exception_groups_window_excludes_old_and_future_errors() -> None:
    now = tests.helpers.factories.peri_scribe.monitor.status.NOW
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        *(
            tests.helpers.factories.peri_scribe.monitor.status.record(
                "Retry",
                exception="TimeoutError: timed out",
                when=when,
            )
            for when in (
                now - dt.timedelta(hours=48, microseconds=1),
                now - dt.timedelta(hours=48),
                now + dt.timedelta(seconds=1),
            )
        ),
    )
    groups = peri_scribe.monitor.status.exception_groups(
        history,
        peri_scribe.monitor.status.evidence(history),
        now,
    )
    assert groups[0].occurrences == 1


def test_exception_groups_keep_sources_separate() -> None:
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        *(
            tests.helpers.factories.peri_scribe.monitor.status.record(
                "Retry",
                exception="TimeoutError: timed out",
                feed=feed,
            )
            for feed in ("alpha", "beta")
        ),
    )
    expected_count = 2
    assert (
        len(
            peri_scribe.monitor.status.exception_groups(
                history,
                peri_scribe.monitor.status.evidence(history),
                tests.helpers.factories.peri_scribe.monitor.status.NOW,
            ),
        )
        == expected_count
    )


def test_signature_normalizes_incidental_values_and_preserves_http_code() -> None:
    assert (
        peri_scribe.monitor.status.signature(
            (
                "Traceback...\nHTTPError: 429 request "
                "01234567-abcd-abcd-abcd-0123456789ab at 2026-09-16T08:00:00Z "
                "object 0xabc"
            ),
        )
        == "HTTPError: 429 request <id> at <time> object <address>"
    )
    assert peri_scribe.monitor.status.signature("") == "Unknown exception"


@pytest.mark.parametrize("future_first", [False, True])
def test_coverage_metric_accepts_recent_entries_alongside_future_progress(
    *,
    future_first: bool,
) -> None:
    now = tests.helpers.factories.peri_scribe.monitor.status.NOW
    records = (
        tests.helpers.factories.peri_scribe.monitor.status.record("Recent"),
        tests.helpers.factories.peri_scribe.monitor.status.record(
            "Future",
            when=now + dt.timedelta(days=3),
        ),
    )
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        *(reversed(records) if future_first else records),
    )
    assert (
        peri_scribe.monitor.status.coverage_metric(history, now).health
        == peri_scribe.monitor.status.Health.GOOD
    )


def test_project_report_generation_does_not_require_attention() -> None:
    view = peri_scribe.monitor.status.project(
        tests.helpers.factories.peri_scribe.monitor.status.report_build(),
        tests.helpers.factories.peri_scribe.monitor.status.files(),
        tests.helpers.factories.peri_scribe.monitor.status.NOW,
    )
    assert view.overview.health == peri_scribe.monitor.status.Health.GOOD


@pytest.mark.parametrize(
    ("report_age", "health"),
    [
        (dt.timedelta(hours=5), peri_scribe.monitor.status.Health.WARNING),
        (dt.timedelta(hours=7), peri_scribe.monitor.status.Health.BAD),
    ],
)
def test_project_report_generation_preserves_freshness_alerts(
    report_age: dt.timedelta,
    health: peri_scribe.monitor.status.Health,
) -> None:
    view = peri_scribe.monitor.status.project(
        tests.helpers.factories.peri_scribe.monitor.status.report_build(
            report_age=report_age,
        ),
        tests.helpers.factories.peri_scribe.monitor.status.files(),
        tests.helpers.factories.peri_scribe.monitor.status.NOW,
    )
    assert view.metrics[1].health == health


def test_project_report_generation_keeps_the_last_successful_report_age() -> None:
    now = tests.helpers.factories.peri_scribe.monitor.status.NOW
    view = peri_scribe.monitor.status.project(
        tests.helpers.factories.peri_scribe.monitor.status.report_build(),
        tests.helpers.factories.peri_scribe.monitor.status.files(),
        now,
    )
    report = view.metrics[1]
    assert report.target is not None
    assert report.target.when == now - dt.timedelta(minutes=2)
    assert report.target.run == "run-1"


def test_project_report_generation_cannot_hide_a_missing_report() -> None:
    view = peri_scribe.monitor.status.project(
        tests.helpers.factories.peri_scribe.monitor.status.report_build(),
        dataclasses.replace(
            tests.helpers.factories.peri_scribe.monitor.status.files(),
            report=peri_scribe.monitor.status.Output(error="Missing", missing=True),
        ),
        tests.helpers.factories.peri_scribe.monitor.status.NOW,
    )
    assert view.metrics[1].health == peri_scribe.monitor.status.Health.BAD


def test_project_report_is_green_after_generation_succeeds() -> None:
    now = tests.helpers.factories.peri_scribe.monitor.status.NOW
    history = peri_scribe.monitor.history.append(
        tests.helpers.factories.peri_scribe.monitor.status.report_build(),
        (
            tests.helpers.factories.peri_scribe.monitor.status.finished(
                "reports",
                run_id="building",
            ),
        ),
        now,
    )
    view = peri_scribe.monitor.status.project(
        history,
        tests.helpers.factories.peri_scribe.monitor.status.files(),
        now,
    )
    assert view.metrics[1].health == peri_scribe.monitor.status.Health.GOOD


@pytest.mark.parametrize("status", ["completed", "failed"])
def test_project_unfinished_report_warns_when_its_run_ends(status: str) -> None:
    now = tests.helpers.factories.peri_scribe.monitor.status.NOW
    history = peri_scribe.monitor.history.append(
        tests.helpers.factories.peri_scribe.monitor.status.report_build(),
        (
            tests.helpers.factories.peri_scribe.monitor.status.record(
                "Finished command",
                run_id="building",
                status=status,
            ),
        ),
        now,
    )
    view = peri_scribe.monitor.status.project(
        history,
        tests.helpers.factories.peri_scribe.monitor.status.files(),
        now,
    )
    assert view.metrics[1].health == peri_scribe.monitor.status.Health.WARNING


def test_project_failed_report_phase_warns_before_command_completion() -> None:
    now = tests.helpers.factories.peri_scribe.monitor.status.NOW
    history = peri_scribe.monitor.history.append(
        tests.helpers.factories.peri_scribe.monitor.status.report_build(),
        (
            tests.helpers.factories.peri_scribe.monitor.status.record(
                "Finished phase",
                phase="reports",
                run_id="building",
                status="failed",
            ),
        ),
        now,
    )
    view = peri_scribe.monitor.status.project(
        history,
        tests.helpers.factories.peri_scribe.monitor.status.files(),
        now,
    )
    assert view.metrics[1].health == peri_scribe.monitor.status.Health.WARNING


@pytest.mark.parametrize(
    ("phase", "health"),
    [
        ("", peri_scribe.monitor.status.Health.WARNING),
        ("fetch", peri_scribe.monitor.status.Health.WARNING),
        ("reports", peri_scribe.monitor.status.Health.ACTIVE),
    ],
)
def test_project_only_report_work_in_a_later_run_explains_report_lag(
    phase: str,
    health: peri_scribe.monitor.status.Health,
) -> None:
    now = tests.helpers.factories.peri_scribe.monitor.status.NOW
    history = peri_scribe.monitor.history.append(
        tests.helpers.factories.peri_scribe.monitor.status.report_build(),
        (
            tests.helpers.factories.peri_scribe.monitor.status.record(
                "Finished command",
                run_id="building",
                status="completed",
            ),
            tests.helpers.factories.peri_scribe.monitor.status.record(
                "Starting command",
                run_id="later",
                command="run",
            ),
            tests.helpers.factories.peri_scribe.monitor.status.record(
                "Starting phase",
                phase=phase,
                run_id="later",
            ),
        ),
        now,
    )
    view = peri_scribe.monitor.status.project(
        history,
        tests.helpers.factories.peri_scribe.monitor.status.files(),
        now,
    )
    assert view.metrics[1].health == health


@pytest.mark.parametrize(
    ("files", "health"),
    [
        (
            peri_scribe.monitor.status.Files(
                kmz=peri_scribe.monitor.status.Output(),
                report=peri_scribe.monitor.status.Output(),
                pending=("reports",),
            ),
            peri_scribe.monitor.status.Health.WARNING,
        ),
        (
            peri_scribe.monitor.status.Files(
                kmz=peri_scribe.monitor.status.Output(),
                report=peri_scribe.monitor.status.Output(),
                error="broken state",
            ),
            peri_scribe.monitor.status.Health.WARNING,
        ),
    ],
)
def test_publication_metric_pending_or_unreadable_state_needs_attention(
    files: peri_scribe.monitor.status.Files,
    health: peri_scribe.monitor.status.Health,
) -> None:
    assert peri_scribe.monitor.status.publication_metric(files, ()).health == health


def test_project_reuses_observations_without_freezing_future_event_visibility() -> None:
    now = tests.helpers.factories.peri_scribe.monitor.status.NOW
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        tests.helpers.factories.peri_scribe.monitor.status.finished(
            "kmz",
            when=now + dt.timedelta(minutes=1),
        ),
    )
    observations = peri_scribe.monitor.status.evidence(history)
    for when in (now, now + dt.timedelta(minutes=2)):
        assert peri_scribe.monitor.status.project(
            history,
            tests.helpers.factories.peri_scribe.monitor.status.files(),
            when,
            observations=observations,
        ) == peri_scribe.monitor.status.project(
            history,
            tests.helpers.factories.peri_scribe.monitor.status.files(),
            when,
        )


def test_exception_groups_keep_unresolved_failures_visible_after_another_retry() -> (
    None
):
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        tests.helpers.factories.peri_scribe.monitor.status.record(
            "Finished command",
            status="failed",
            exception="ValueError: broken",
            run_id="failed",
        ),
        tests.helpers.factories.peri_scribe.monitor.status.record(
            "Retry",
            exception="ValueError: broken",
            run_id="retry",
        ),
    )
    groups = peri_scribe.monitor.status.exception_groups(
        history,
        peri_scribe.monitor.status.evidence(history),
        tests.helpers.factories.peri_scribe.monitor.status.NOW,
    )
    assert groups[0].health == peri_scribe.monitor.status.Health.BAD
    assert groups[0].latest.run == "retry"


def test_recent_metrics_unfinished_run_is_uncertain() -> None:
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        tests.helpers.factories.peri_scribe.monitor.status.record(
            "Starting command",
            command="run",
        ),
    )
    run = dataclasses.replace(
        history.state.runs[0],
        status=peri_scribe.monitor.model.Status.STOPPED,
    )
    history = dataclasses.replace(
        history,
        state=dataclasses.replace(history.state, runs=(run,)),
    )
    assert (
        peri_scribe.monitor.status.recent_metrics(history)[0].health
        == peri_scribe.monitor.status.Health.WARNING
    )


def test_publication_metric_successful_build_without_gate_is_healthy() -> None:
    history = tests.helpers.factories.peri_scribe.monitor.status.history(
        tests.helpers.factories.peri_scribe.monitor.status.finished("kmz"),
    )
    metric = peri_scribe.monitor.status.publication_metric(
        tests.helpers.factories.peri_scribe.monitor.status.files(),
        peri_scribe.monitor.status.evidence(history),
    )
    assert metric.health == peri_scribe.monitor.status.Health.GOOD
    assert metric.target is not None
