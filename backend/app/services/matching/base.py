"""Types shared by every matcher and the Matcher interface.

The chat service depends only on these types, so the matching engine (semantic, fuzzy or a
combination) can change without touching routes or repositories.
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class MatchCandidate:
    """Something the operator's words are compared with: a problem of the knowledge base.

    Attributes:
        id: Id of the problem.
        text: The text compared with the operator's words (the problem description).
        details: Causes and solutions, never compared: only shown to the optional LLM, so it
            has something to choose with.
    """

    id: int
    text: str
    details: str = ""


@dataclass(frozen=True)
class MatchResult:
    """A candidate that passed the matcher, with its similarity score (0-1)."""

    candidate: MatchCandidate
    score: float


class Matcher(ABC):
    """Interface of a matcher."""

    @abstractmethod
    def match(self, query: str, candidates: Sequence[MatchCandidate]) -> list[MatchResult]:
        """Returns the candidates that match the query, best first.

        Args:
            query: Free text typed by the operator.
            candidates: Problems that apply to the operator's context.

        Returns:
            Matching results; an empty list means no match above the threshold.
        """


def sort_results(results: list[MatchResult]) -> list[MatchResult]:
    """Orders results so that the same input always gives the same order.

    Args:
        results: Unordered results.

    Returns:
        Results by score (highest first), then by id.
    """
    return sorted(results, key=lambda result: (-result.score, result.candidate.id))
