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
        message = f"rclone sync to {DESTINATION} failed with status {status}."
        self.add_note(f"{message} {detail}".rstrip())


@click.command(
    help=(
        f"{peri_scribe.cli_help.SYNC_KMZ_HELP}\n\n"
        f"rclone sync makes {DESTINATION} match YEAR_DIRECTORY/maps, including "
        "deleting remote files absent from that directory. "
        f"{peri_scribe.cli_options.year_directory_default_help()}"
    ),
)
@click.argument(
    "year_directory",
    callback=peri_scribe.cli_options.command_year_directory,
    type=click.Path(path_type=pathlib.Path, exists=True, file_okay=False),
    required=False,
)
@peri_scribe.logging.log_command
def sync_kmz(year_directory: pathlib.Path) -> None:
    """Give each upload its own phase so only a successful upload proves recovery.

    Args:
        year_directory: The directory containing the maps and diagnostic logs.
    """
    maps = year_directory.absolute() / peri_scribe.paths.MAPS_DIRECTORY_NAME
    with peri_scribe.logging.log_phase(
        peri_scribe.phases.Phase.UPLOAD_MAPS,
        source=maps,
        destination=DESTINATION,
    ):
        asyncio.run(upload_maps(maps))


async def upload_maps(maps: pathlib.Path) -> None:
    """Keep rclone's reason for failure in the exception shown by the monitor.

    Args:
        maps: Directory containing the KMZ and update viewer files.

    Raises:
        click.ClickException: If rclone cannot start.
        UploadFailed: If rclone reports a failed sync.
    """
    try:
        process = await asyncio.create_subprocess_exec(
            "rclone",
            "sync",
            str(maps),
            DESTINATION,
            # PeriScribe timestamps each attempt. A second timestamp in the error
            # message would split repeated failures into separate monitor groups.
            "--log-format",
            "",
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as error:
        message = f"Could not start rclone for {DESTINATION}. {error}"
        raise click.ClickException(message) from error
    _, errors = await process.communicate()
    click.echo(errors, err=True, nl=False)
    if status := process.returncode:
        raise UploadFailed(status, errors)
