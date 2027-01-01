"""Report map uploads separately from successful local builds.

[Monitor evidence](../../docs/algorithms/monitor-evidence.md).
"""

import asyncio
import pathlib

import click

import peri_scribe.cli_help
import peri_scribe.cli_options
import peri_scribe.logging
import peri_scribe.paths
import peri_scribe.phases
import peri_scribe.pipeline_state


DESTINATION = "PeriScribe:peri-scribe"
MAXIMUM_DIAGNOSTIC_BYTES = 2048


class UploadFailed(click.exceptions.Exit):
    """Preserve rclone's exit code and give the monitor a stable exception summary."""

    def __init__(self, status: int, errors: bytes) -> None:
        """Keep the last part of stderr on one line for exception grouping.

        Args:
            status: The exit code or negative signal number returned by the process.
            errors: The full diagnostic output also sent to the console.
        """
        super().__init__(status if status > 0 else 128 - status)
        tail = errors[-MAXIMUM_DIAGNOSTIC_BYTES:].decode(errors="replace")
        detail = " ".join(tail.splitlines())
        message = f"rclone copyto to {DESTINATION} failed with status {status}."
        self.add_note(f"{message} {detail}".rstrip())


@click.command(
    help=(
        f"{peri_scribe.cli_help.SYNC_KMZ_HELP}\n\n"
        "Copy only the current KMZ, updates.html and updates.json. "
        f"{peri_scribe.cli_options.year_directory_default_help()}"
    ),
)
@peri_scribe.cli_options.year_command
@peri_scribe.logging.log_command
def sync_kmz(year_directory: pathlib.Path) -> None:
    """Give each upload its own phase so only a successful upload proves recovery.

    Args:
        year_directory: The annual dataset containing the maps to upload.
    """
    with peri_scribe.pipeline_state.run_lease(year_directory) as descriptor:
        if descriptor is not None and not (year_directory / "finalized").exists():
            publish(year_directory, descriptor)


def publish(
    year_directory: pathlib.Path,
    descriptor: int,
    *,
    annual_only: bool = False,
) -> None:
    """Retry an archive without ever replacing the shared live viewer.

    Args:
        year_directory: Locked dataset whose outputs are ready.
        descriptor: Writer lease to retain throughout each transfer.
        annual_only: Copy the completed earlier KMZ by itself.
    """
    maps = year_directory.absolute() / peri_scribe.paths.MAPS_DIRECTORY_NAME
    with peri_scribe.logging.log_phase(
        peri_scribe.phases.Phase.UPLOAD_MAPS,
        source=maps,
        destination=DESTINATION,
    ):
        paths = [peri_scribe.paths.kmz_path(year_directory)]
        if not annual_only:
            paths.extend((maps / "updates.html", maps / "updates.json"))
        for path in paths:
            asyncio.run(upload_file(path, descriptor))


async def upload_file(path: pathlib.Path, descriptor: int) -> None:
    """Keep rclone's reason for failure in the exception shown by the monitor.

    Args:
        path: Local file whose name is also the public object name.
        descriptor: Keep the lease alive if the parent exits during transfer.

    Raises:
        click.ClickException: If rclone cannot start.
        UploadFailed: If rclone reports a failed sync.
    """
    try:
        process = await asyncio.create_subprocess_exec(
            "rclone",
            "copyto",
            str(path),
            f"{DESTINATION}/{path.name}",
            # At rollover, unchanged HTML can have a new timestamp. Copying the
            # S3 object just to set that timestamp can fail and block updates.json.
            "--no-update-modtime",
            # PeriScribe timestamps each attempt. A second timestamp in the error
            # message would split repeated failures into separate monitor groups.
            "--log-format",
            "",
            stderr=asyncio.subprocess.PIPE,
            pass_fds=(descriptor,),
        )
    except OSError as error:
        message = f"Could not start rclone for {DESTINATION}. {error}"
        raise click.ClickException(message) from error
    _, errors = await process.communicate()
    click.echo(errors, err=True, nl=False)
    if status := process.returncode:
        raise UploadFailed(status, errors)
