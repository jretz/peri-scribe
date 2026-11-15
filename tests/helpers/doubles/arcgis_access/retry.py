"""Replace retry dependencies with controlled test doubles."""

from __future__ import annotations

import collections.abc
import functools
import types
import typing

import requests
import tenacity

import arcgis_access.retry


if typing.TYPE_CHECKING:
    import pytest


def stub_sleep(
    monkeypatch: pytest.MonkeyPatch,
    sleep: collections.abc.Callable[[float], None],
) -> None:
    """Record retry delays without replacing the interpreter's shared sleep function.

    The copied namespace keeps Tenacity's real retry policies and supplies its explicit
    sleep callback only to retry objects constructed by the module under test.

    Args:
        monkeypatch: Restore the module's dependency namespace after the test.
        sleep: Observe each requested delay without waiting.
    """
    dependencies = types.SimpleNamespace(**vars(tenacity))
    dependencies.Retrying = functools.partial(tenacity.Retrying, sleep=sleep)
    monkeypatch.setattr(arcgis_access.retry, "tenacity", dependencies)


def raise_disconnected_query() -> None:
    """Simulate a disconnected query that exhausts the retry policy.

    Raises:
        requests.exceptions.ConnectionError: Always, to exercise serializable failure
            logging.
    """
    message = "Disconnected"
    raise requests.exceptions.ConnectionError(message)
