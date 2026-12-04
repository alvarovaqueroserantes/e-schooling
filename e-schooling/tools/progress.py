"""The channel a long-running tool reports its progress through.

The generation tools take minutes: the sequencer nine, and a batch of guides
more. Run from the terminal, printing is enough; when the service launches them
to show on screen, the same fact is needed as a number.

The alternative was for the service to read the console output and parse it. This
project already knows how that ends: any code interpreting loosely structured
text needs guards, and none are needed here because whoever knows the progress
can simply say it.
"""

from __future__ import annotations

from typing import Protocol


# The shape of every progress callback. A tool run from the terminal falls back to
# `print_progress`; when the service runs it as a task, `tasks.reporter()` passes
# one that stores `done` and `total` for the screen.
class Reporter(Protocol):
    def __call__(
        self, message: str, done: int | None = None, total: int | None = None
    ) -> None: ...


def print_progress(message: str, done: int | None = None, total: int | None = None) -> None:
    """The behaviour it always had: to the console, and without numbers."""
    print(message, flush=True)
