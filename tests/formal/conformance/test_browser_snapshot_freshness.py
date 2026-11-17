"""Snapshot-age alerts follow displayed evidence through checked browser histories."""

import json
import pathlib
import shutil

import tests.formal.helpers.corpus
import tests.formal.helpers.observers
import tests.formal.helpers.process


def test_create_snapshot_monitor_refines_tlc_histories(tmp_path: pathlib.Path) -> None:
    states = tests.formal.helpers.corpus.states(
        "BrowserSnapshotFreshness",
        "BrowserSnapshotFreshness",
        tmp_path,
    )
    expected_states = 1464
    assert len(states) == expected_states
    cases = [
        {
            "trace": tests.formal.helpers.observers.sequence(state["trace"]),
            "clock": int(state["clock"]),
            "loaded": state["loaded"] == "TRUE",
            "generatedAt": int(state["generatedAt"]),
            "alert": state["alert"] == "TRUE",
            "ageMinutes": int(state["ageMinutes"]),
        }
        for state in states
    ]
    traces = {
        tuple(tests.formal.helpers.observers.sequence(state["trace"]))
        for state in states
    }
    assert ("origin", "beyond", "boundary") in traces
    assert ("origin", "later", "current") in traces
    assert ("later", "origin", "not modified") in traces
    node = shutil.which("node")
    assert node is not None, "Run mise formal-conformance to provide Node"
    result = tests.formal.helpers.process.run(
        [
            node,
            "--single-threaded",
            str(pathlib.Path(__file__).parents[1] / "helpers/browser_snapshot.mjs"),
        ],
        standard_input=json.dumps(cases),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout) == {"checked": expected_states}
