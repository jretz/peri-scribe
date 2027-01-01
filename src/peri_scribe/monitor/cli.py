"""Load the interactive observer only when its command is selected."""

import pathlib

import click

import peri_scribe.cli_help
import peri_scribe.cli_options
import peri_scribe.monitor.app
import peri_scribe.paths
import peri_scribe.sources.catalog


@click.command(
    help=(
        f"{peri_scribe.cli_help.MONITOR_HELP} "
        f"{peri_scribe.cli_options.year_directory_default_help()}"
    ),
)
@peri_scribe.cli_options.year_command
def monitor(year_directory: pathlib.Path) -> None:
    """Watch the shared logs and the year's report without taking the pipeline lock.

    Args:
        year_directory: The annual dataset containing the report.
    """
    peri_scribe.monitor.app.MonitorApp(
        year_directory,
        peri_scribe.paths.markdown_report_path(year_directory),
        peri_scribe.sources.catalog.configured_phase_branches(),
    ).run()
