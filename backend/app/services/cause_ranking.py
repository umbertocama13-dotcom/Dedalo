"""Orders the causes of a problem for the operator.

Causes that solved the problem more often come first; without statistics, or between causes
solved the same number of times, the order is the one the expert wrote (cause number).
Solutions always keep the written order. Pure logic: the counts are read by the caller.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Solution:
    """A possible solution of a cause; ``position`` is its number within the cause."""

    position: int
    description: str


@dataclass(frozen=True)
class Cause:
    """A possible cause of a problem; ``position`` is its number (Causa 1, 2, 3...)."""

    position: int
    description: str
    solutions: tuple[Solution, ...] = ()


@dataclass(frozen=True)
class RankedCause:
    """A cause in the order shown to the operator, with how often it solved the problem."""

    cause: Cause
    resolved_count: int


def rank_causes(causes: Sequence[Cause], resolved_counts: Mapping[int, int]) -> list[RankedCause]:
    """Orders the causes of one problem.

    Args:
        causes: Causes of the problem, in any order.
        resolved_counts: Times each cause solved the problem, by cause number. Numbers of
            causes that no longer exist are ignored.

    Returns:
        The causes, most often resolving first, then by cause number; the solutions of each
        cause ordered by their number.
    """
    ranked = [
        RankedCause(
            cause=replace(cause, solutions=tuple(sorted(cause.solutions, key=lambda solution: solution.position))),
            resolved_count=resolved_counts.get(cause.position, 0),
        )
        for cause in causes
    ]
    return sorted(ranked, key=lambda item: (-item.resolved_count, item.cause.position))
