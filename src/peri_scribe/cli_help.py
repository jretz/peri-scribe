"""Share each command summary between root and command-specific help."""

RUN_HELP = "Run the PeriScribe pipeline."

SYNC_KMZ_HELP = "Upload the current KMZ and viewer files to public storage."

COLORMAP_HELP = "Preview the progression-ring colors in a truecolor terminal."

VALIDATE_HELP = (
    "Validate that the current year's sources cover a complete snapshot of every feed."
)

LATENCIES_HELP = (
    "Chart how long pipeline runs take and the estimated delay from source "
    "perimeter publication to the end of a run that produces a KMZ."
)

MONITOR_HELP = (
    "Observe live logs, pipeline phases, run history, and the current report."
)
