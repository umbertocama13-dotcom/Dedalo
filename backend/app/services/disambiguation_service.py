"""Deterministic choice question, used when the problems cannot be ranked with confidence.

The options are the problem descriptions themselves, so no expert has to write questions in
advance and no text is generated.
"""

from collections.abc import Sequence

from app.schemas.chat import ChoiceOption, FollowUp
from app.services.matching.base import MatchResult

CHOICE_QUESTION = "Quale di queste descrive meglio la situazione?"


def build_choice(results: Sequence[MatchResult], low_confidence: bool, score_gap: float) -> FollowUp | None:
    """Builds a choice question, or returns None when the ranking is already clear.

    The question is about the problems still "in the race": those scoring within
    ``score_gap`` of the best one, or all of them when the best one is uncertain. Problems
    with the very same description cannot be told apart by the operator: they share an option.

    Args:
        results: Problems ordered by score.
        low_confidence: True if the best score is below the match threshold.
        score_gap: Maximum score distance for two problems to count as tied.

    Returns:
        The question with one option per description, or None.
    """
    if not results:
        return None

    if low_confidence:
        contenders = list(results)
    else:
        # Rounded because scores are rounded to 4 decimals and 0.70 - 0.65 is 0.04999... in floating point.
        contenders = [result for result in results if round(results[0].score - result.score, 4) < score_gap]

    groups: dict[str, list[int]] = {}
    for result in contenders:
        groups.setdefault(result.candidate.text, []).append(result.candidate.id)
    # One description and a sure answer: nothing to ask. With an uncertain answer the single
    # option becomes a confirmation ("this one" or "none of these").
    if len(groups) == 1 and not low_confidence:
        return None
    return FollowUp(
        type="choice",
        question=CHOICE_QUESTION,
        options=[ChoiceOption(label=label, problem_ids=ids) for label, ids in groups.items()],
    )
