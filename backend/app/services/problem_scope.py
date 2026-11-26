"""Decides whether a problem applies to what the operator selected in the chat.

Pure logic, without database access: the repository loads the flags, this module only
applies the rules, so they are tested on their own (tests/test_problem_scope.py).

The rules (a missing flag never restricts anything):

* lines: no line flagged = every line; otherwise the operator's line must be flagged;
* components, only if the operator chose one: no component flagged on the operator's line =
  the whole line (future components included); otherwise the chosen one must be flagged;
* models and variants, only if the operator chose a model: no model and no variant flagged =
  every model. Otherwise, with a variant chosen, the variant or its model must be flagged;
  with only the model chosen, the model or at least one of its variants must be flagged
  (the operator does not know the variant, so a problem of one of them may be the one).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ProblemScope:
    """The flags of one problem.

    Attributes:
        line_ids: Flagged lines.
        component_ids_by_line: Flagged components, grouped by their line.
        model_ids: Models flagged by name (all their variants).
        variant_ids: Single flagged variants.
        variant_model_ids: Models of the flagged variants, to answer an operator who chose
            only the model.
    """

    line_ids: frozenset[int] = frozenset()
    component_ids_by_line: Mapping[int, frozenset[int]] = field(default_factory=dict)
    model_ids: frozenset[int] = frozenset()
    variant_ids: frozenset[int] = frozenset()
    variant_model_ids: frozenset[int] = frozenset()

    def __post_init__(self) -> None:
        """Refuses component flags on a line that is not flagged, as the database does."""
        unflagged = sorted(line for line, ids in self.component_ids_by_line.items() if ids and line not in self.line_ids)
        if unflagged:
            raise ValueError(f"components flagged on line(s) {unflagged}, which are not flagged")


@dataclass(frozen=True)
class OperatorContext:
    """What the operator selected before describing the problem.

    Attributes:
        line_id: The operator's line (always set).
        component_id: Chosen component, or None for "any".
        model_id: Chosen model, or None for "any".
        variant_id: Chosen variant of ``model_id``, or None for "any".
    """

    line_id: int
    component_id: int | None = None
    model_id: int | None = None
    variant_id: int | None = None

    def __post_init__(self) -> None:
        """Refuses a variant without its model: the interface always picks the model first."""
        if self.variant_id is not None and self.model_id is None:
            raise ValueError("variant_id requires model_id: a variant always belongs to a model")


def applies_to(scope: ProblemScope, context: OperatorContext) -> bool:
    """Tells whether a problem must be proposed in the operator's context.

    Args:
        scope: Flags of the problem.
        context: Selections of the operator.

    Returns:
        True when the line, component and model rules all hold.
    """
    return _line_matches(scope, context) and _component_matches(scope, context) and _model_matches(scope, context)


def _line_matches(scope: ProblemScope, context: OperatorContext) -> bool:
    return not scope.line_ids or context.line_id in scope.line_ids


def _component_matches(scope: ProblemScope, context: OperatorContext) -> bool:
    if context.component_id is None:
        return True
    flagged = scope.component_ids_by_line.get(context.line_id, frozenset())
    return not flagged or context.component_id in flagged


def _model_matches(scope: ProblemScope, context: OperatorContext) -> bool:
    if context.model_id is None or not (scope.model_ids or scope.variant_ids):
        return True
    if context.model_id in scope.model_ids:
        return True
    if context.variant_id is not None:
        return context.variant_id in scope.variant_ids
    return context.model_id in scope.variant_model_ids
