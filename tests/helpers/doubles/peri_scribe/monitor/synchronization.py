"""Expose tab-worker admission separately from preparation and final layout."""

import asyncio
import collections.abc
import contextlib
import dataclasses
import functools
import threading
import typing

import textual.message
import textual.message_pump
import textual.widgets


if typing.TYPE_CHECKING:
    import pytest


@dataclasses.dataclass(frozen=True, kw_only=True)
class ControlMessages:
    """Let a bubbled control trail callbacks already queued on each ancestor."""

    field: textual.widgets.Input
    pending: dict[
        textual.message_pump.MessagePump,
        tuple[
            collections.abc.Callable[[textual.message.Message], bool],
            textual.message.Message,
        ],
    ] = dataclasses.field(default_factory=dict)
    released: asyncio.Event = dataclasses.field(default_factory=asyncio.Event)

    def post_message(
        self,
        node: textual.message_pump.MessagePump,
        operation: collections.abc.Callable[[textual.message.Message], bool],
        message: textual.message.Message,
    ) -> bool:
        """Defer a control until its node receives another queue callback.

        Args:
            node: The next widget or app on the control's bubble route.
            operation: The node's native message admission.
            message: The attempted message admission.

        Returns:
            Whether the native or deferred queue accepted the message.
        """
        if (
            isinstance(message, textual.widgets.Input.Changed)
            and (message.input is self.field)
            and not self.released.is_set()
        ):
            self.pending[node] = operation, message
            return True
        return operation(message)

    def call_later(
        self,
        node: textual.message_pump.MessagePump,
        operation: collections.abc.Callable[..., bool],
        callback: collections.abc.Callable[..., object],
        *arguments: object,
        **keywords: object,
    ) -> bool:
        """Admit an arrived change before acknowledging the node's next barrier.

        Args:
            node: The widget or app receiving a queue callback.
            operation: The node's native callback admission.
            callback: The callback to admit after the pending control.
            arguments: Positional callback arguments.
            keywords: Named callback arguments.

        Returns:
            Whether the native queue accepted the callback.
        """
        if pending := self.pending.pop(node, None):
            post_message, message = pending
            post_message(message)
        return operation(callback, *arguments, **keywords)

    def release(self) -> None:
        """Release existing and later arrivals before terminal fixture teardown."""
        self.released.set()
        for post_message, message in self.pending.values():
            post_message(message)
        self.pending.clear()


@contextlib.contextmanager
def defer_input_changes(
    field: textual.widgets.Input,
    monkeypatch: pytest.MonkeyPatch,
) -> collections.abc.Generator[None]:
    """Exercise ancestor queue ordering without delaying terminal refreshes.

    A parent can acknowledge a queued callback before a child's control bubbles to it.
    Each arrived change therefore waits until its node receives another callback.
    Draining children before parents admits the complete route in one pass. Parallel
    callbacks may need several passes before the app sees the control.

    Args:
        field: The real input whose change follows the terminal's native bubble route.
        monkeypatch: Restores node methods after releasing every gated message.

    Yields:
        Control while the test sends and settles one input change.
    """
    controls = ControlMessages(field=field)
    with monkeypatch.context() as patches:
        for node in field.ancestors_with_self:
            patches.setattr(
                node,
                "post_message",
                functools.partial(controls.post_message, node, node.post_message),
            )
            patches.setattr(
                node,
                "call_later",
                functools.partial(controls.call_later, node, node.call_later),
            )
        try:
            yield
        finally:
            controls.release()


@contextlib.contextmanager
def release_on_exit(
    released: asyncio.Event | threading.Event,
) -> collections.abc.Generator[None]:
    """Unblock a worker even when its scenario is interrupted before admission.

    Enter before awaiting the worker's start signal. The owning monitor fixture
    joins work after the gate opens, before restoring its monkeypatches.

    Args:
        released: The gate keeping the scenario's worker alive.

    Yields:
        Control while the scenario admits and checks the worker.
    """
    try:
        yield
    finally:
        released.set()


def interrupt_cleanup(failure: BaseException, *arguments: object) -> typing.Never:
    """Deliver cancellation at the first suspension after a scenario fails.

    Raises the supplied scenario failure before cancellation can be delivered.

    Args:
        failure: The scenario error that cleanup must preserve.
        arguments: Arguments supplied by the observed callback boundary.
    """
    task = asyncio.current_task()
    assert task is not None
    asyncio.get_running_loop().call_soon(task.cancel)
    raise failure


@dataclasses.dataclass(frozen=True, kw_only=True)
class Activation:
    """Hold a dispatched navigation worker before it schedules table preparation."""

    operation: collections.abc.Callable[[str], collections.abc.Awaitable[None]]
    started: asyncio.Event = dataclasses.field(default_factory=asyncio.Event)
    released: asyncio.Event = dataclasses.field(default_factory=asyncio.Event)

    async def activate(self, name: str) -> None:
        """Expose admission before continuing the real tab activation.

        Args:
            name: The requested terminal tab.
        """
        self.started.set()
        await self.released.wait()
        await self.operation(name)


@dataclasses.dataclass(frozen=True, kw_only=True)
class Cancellation:
    """Keep task cleanup pending after cancellation has been delivered."""

    started: asyncio.Event = dataclasses.field(default_factory=asyncio.Event)
    cancelling: asyncio.Event = dataclasses.field(default_factory=asyncio.Event)
    released: asyncio.Event = dataclasses.field(default_factory=asyncio.Event)

    async def wait(self) -> None:
        """Expose cancellation cleanup independently of the caller requesting it."""
        self.started.set()
        try:
            await self.released.wait()
        finally:
            self.cancelling.set()
            await self.released.wait()
