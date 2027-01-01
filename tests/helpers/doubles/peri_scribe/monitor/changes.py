"""Deterministic native-notification streams for directory and shutdown scenarios."""

import asyncio
import collections.abc
import functools
import pathlib

import watchfiles

import peri_scribe.monitor.changes


async def annual_watch(
    attached: asyncio.Queue[tuple[pathlib.Path, ...]],
    *paths: pathlib.Path,
    log_hint: bool,
    stop_event: asyncio.Event,
    **options: object,
) -> collections.abc.AsyncIterator[set[tuple[watchfiles.Change, str]]]:
    """Let the session control how long each native watch stays attached.

    Args:
        attached: Receives each set of directories as observation begins.
        paths: Directories passed to the native watcher.
        log_hint: Whether a shared log has activity before the clock advances.
        stop_event: The current watch's cooperative stop signal.
        **options: Other native notification settings.

    Yields:
        The optional log notification and a report change in the new year.
    """
    attached.put_nowait(paths)
    if paths[0].name == "2027":
        yield {(watchfiles.Change.modified, str(paths[0] / "reports" / "report.md"))}
    elif log_hint:
        yield {(watchfiles.Change.modified, str(paths[1] / "2027-01.jsonl"))}
    await stop_event.wait()


async def notifications(
    stopped: asyncio.Event,
    create: pathlib.Path | None = None,
    changed: pathlib.Path | None = None,
) -> collections.abc.AsyncIterator[set[tuple[int, str]]]:
    """Yield a notification before cooperative shutdown, optionally creating a folder.

    Args:
        stopped: The watcher shutdown signal.
        create: A directory appearing while the watch is active.
        changed: An existing watched directory replaced without changing its path.

    Yields:
        One change batch before shutdown.
    """
    if create is not None:
        await asyncio.to_thread(create.mkdir)
    await asyncio.sleep(0)
    yield {(1, str(changed or create))}
    stopped.set()


async def collect(directory: pathlib.Path, stopped: asyncio.Event) -> list[None]:
    """Consume all hints without depending on native event timing.

    Args:
        directory: The isolated year directory.
        stopped: The watcher's shutdown signal.

    Returns:
        Every delivered change hint.
    """
    return [
        hint async for hint in peri_scribe.monitor.changes.watch(directory, stopped)
    ]


async def stop_during_retry(
    directory: pathlib.Path,
    stopped: asyncio.Event,
) -> list[None]:
    """Arrange shutdown at the next suspension inside a retry wait.

    Args:
        directory: The isolated year directory.
        stopped: The watcher's shutdown signal.

    Returns:
        The hints delivered before shutdown.
    """
    asyncio.get_running_loop().call_soon(stopped.set)
    return await collect(directory, stopped)


async def create_during_retry(
    directory: pathlib.Path,
    stopped: asyncio.Event,
) -> list[None]:
    """Let a year directory appear while initial discovery is waiting to retry.

    Args:
        directory: The isolated year directory that does not exist yet.
        stopped: The watcher's shutdown signal.

    Returns:
        The hints delivered after the directory appears.
    """
    create = functools.partial(directory.mkdir, parents=True)
    asyncio.get_running_loop().call_soon(create)
    return await collect(directory, stopped)
