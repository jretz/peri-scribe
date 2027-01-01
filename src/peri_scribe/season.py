"""Coordinate annual collection under the two year leases.

[Year rollover](../../docs/algorithms/year-rollover.md)
"""

from __future__ import annotations

import contextlib
import datetime as dt
import importlib
import pathlib
import shutil
import tempfile
import typing

import click
import pydantic
import structlog

import peri_scribe.durable_file
import peri_scribe.paths
import peri_scribe.pipeline_state


logger = structlog.get_logger()


class Season(pydantic.BaseModel):
    """A completed seed can survive failed collections and partial downstream work."""

    model_config = pydantic.ConfigDict(frozen=True, extra="forbid")
    inherited: bool = False
    collected_at: pydantic.AwareDatetime | None = None


def state_path(directory: pathlib.Path) -> pathlib.Path:
    """Locate the durable annual checkpoint.

    Args:
        directory: Selected annual dataset.

    Returns:
        The checkpoint in the selected dataset.
    """
    return directory / "season.json"


def read(directory: pathlib.Path) -> Season | None:
    """Require complete and valid state whenever a checkpoint exists.

    Args:
        directory: Selected annual dataset.

    Returns:
        The saved seed and assessment time, or None before initialization.
    """
    try:
        return Season.model_validate_json(state_path(directory).read_bytes())
    except FileNotFoundError:
        return None


def save(directory: pathlib.Path, state: Season) -> None:
    """Publish the checkpoint only after all its dependencies are available.

    Args:
        directory: Selected annual dataset.
        state: Completed initialization and collection evidence.
    """
    peri_scribe.durable_file.at(state_path(directory)).replace_text(
        state.model_dump_json(),
    )


def collected(directory: pathlib.Path) -> None:
    """Keep the assessment clock even for a successful unchanged fetch.

    Args:
        directory: Selected annual dataset.
    """
    state = read(directory)
    if state is not None:
        save(
            directory,
            Season(inherited=state.inherited, collected_at=dt.datetime.now(dt.UTC)),
        )


def offline_time(directory: pathlib.Path) -> dt.datetime:
    """Require a successful collection before regenerating an archive.

    Args:
        directory: Selected annual dataset.

    Returns:
        The last successful collection in the selected year.

    Raises:
        click.UsageError: This year has no completed collection.
    """
    state = read(directory)
    if state is None or state.collected_at is None:
        message = f"No successful collection recorded for {directory}"
        raise click.UsageError(message)
    return state.collected_at


def inherit_file(
    source: pathlib.Path,
    target: pathlib.Path,
    *,
    link: bool = False,
) -> None:
    """Seed once and leave later refreshes in the new dataset untouched.

    Hard links are safe for read-only inputs replaced as whole files. Copy across
    filesystems or when the source will be modified independently.

    Args:
        source: Earlier dataset's input.
        target: Its independent name in the selected dataset.
        link: Prefer a hard link for files replaced as a unit.
    """
    if not source.is_file() or target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temporary:
        staged = pathlib.Path(temporary) / "file"
        if link:
            with contextlib.suppress(OSError):
                staged.hardlink_to(source)
        if not staged.exists():
            shutil.copy2(source, staged)
        staged.replace(target)


def initialize(directory: pathlib.Path, previous: pathlib.Path | None) -> None:
    """Publish the baseline before any network worker can save its first result.

    Args:
        directory: Selected annual dataset.
        previous: Leased earlier dataset for an incremental start, if present.
    """
    if read(directory) is not None:
        return
    if previous is not None:
        for name, link in (
            ("buildings.sqlite", True),
            ("cities.sqlite", True),
            ("CA_border_with_AZ_NV_and_OR.gpkg", True),
            ("evacuations.gpkg", False),
            ("fetch_state.json", False),
        ):
            inherit_file(
                previous / "sources" / name,
                directory / "sources" / name,
                link=link,
            )
        rollover = importlib.import_module("peri_scribe.sources.rollover")
        rollover.seed(previous, directory)
        inherit_file(
            previous / "derived" / "fire_updates_state.json",
            directory / "derived" / "fire_updates_state.json",
        )
    peri_scribe.pipeline_state.require_stages(
        directory,
        peri_scribe.pipeline_state.DERIVED_STAGES,
        unconditional=True,
    )
    save(directory, Season(inherited=previous is not None))


@contextlib.contextmanager
def leases(
    directory: pathlib.Path,
    *,
    live: bool,
) -> typing.Generator[tuple[int, pathlib.Path | None, int | None] | None]:
    """Acquire earlier years first and release both on every exit.

    Args:
        directory: Selected annual dataset.
        live: Reserve the prior year when seeding or closeout needs it.

    Yields:
        The selected lease and optional earlier writer, or None on contention.
    """
    previous = directory.with_name(str(int(directory.name) - 1))
    with contextlib.ExitStack() as stack:
        old = None
        if (
            live
            and previous.is_dir()
            and (read(directory) is None or not (previous / "closed").exists())
        ):
            old = stack.enter_context(peri_scribe.pipeline_state.run_lease(previous))
            if old is None:
                yield None
                return
        descriptor = stack.enter_context(
            peri_scribe.pipeline_state.run_lease(directory),
        )
        if descriptor is None:
            yield None
            return
        yield descriptor, previous if old is not None else None, old


def finish(previous: pathlib.Path, descriptor: int, *, publish: bool) -> None:
    """Finish saved December work and retry only its annual upload on failure.

    Args:
        previous: Leased prior dataset.
        descriptor: Lease to pass to the file transfer.
        publish: Also copy the archived KMZ to public storage.
    """
    updates = importlib.import_module("peri_scribe.fire_updates")
    pipeline = importlib.import_module("peri_scribe.pipeline")
    publishing = importlib.import_module("peri_scribe.upload")
    done = previous / "finalized"
    if not done.exists():
        updates.recover_updates(previous)
        if (
            peri_scribe.pipeline_state.has_deferred_inputs(previous)
            or peri_scribe.pipeline_state.read_state(previous).remaining
            or not peri_scribe.paths.kmz_path(previous).is_file()
        ):
            state = read(previous)
            with peri_scribe.paths.REFERENCE.set(state.collected_at if state else None):
                pipeline.run_selected_stages(
                    previous,
                    1,
                    len(pipeline.PIPELINE_STAGES) - 1,
                    full_fetch_interval=None,
                    unconditional=True,
                )
            peri_scribe.pipeline_state.clear_deferred_inputs(previous)
        done.touch()
    if publish and not (previous / "closed").exists():
        publishing.publish(previous, descriptor, annual_only=True)
        (previous / "closed").touch()


def prepare(
    directory: pathlib.Path,
    previous: pathlib.Path | None,
    descriptor: int | None,
    *,
    publish: bool,
) -> None:
    """Let live collection proceed when an independent archive build needs retry.

    Args:
        directory: Selected annual dataset.
        previous: Earlier year when seeding or closeout needs it.
        descriptor: Earlier writer lease if held.
        publish: Retry the archive upload as part of closeout.
    """
    if previous is not None and descriptor is not None:
        logging = importlib.import_module("peri_scribe.logging")
        try:
            with logging.command_scope("close-year", previous):
                finish(previous, descriptor, publish=publish)
        except Exception, SystemExit:
            logger.exception(
                "Previous year closeout failed and will be retried",
                year=previous.name,
            )
    initialize(directory, previous)
