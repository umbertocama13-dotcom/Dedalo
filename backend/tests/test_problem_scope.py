"""When a problem applies to what the operator selected: lines, components, models, variants.

Pure logic, no database. Registry used by the tests:

    line 1: components 11, 12        line 2: components 21, 22
    model 100: variants 101, 102     model 200: variants 201, 202
"""

import pytest

from app.services.problem_scope import OperatorContext, ProblemScope, applies_to

EVERYWHERE = ProblemScope()


def scope(
    lines: set[int] | None = None,
    components: dict[int, set[int]] | None = None,
    models: set[int] | None = None,
    variants: dict[int, int] | None = None,
) -> ProblemScope:
    """Builds the flags of a problem; ``variants`` maps each flagged variant to its model."""
    variants = variants or {}
    return ProblemScope(
        line_ids=frozenset(lines or ()),
        component_ids_by_line={line: frozenset(ids) for line, ids in (components or {}).items()},
        model_ids=frozenset(models or ()),
        variant_ids=frozenset(variants),
        variant_model_ids=frozenset(variants.values()),
    )


# --- Lines ----------------------------------------------------------------------------------


def test_problem_without_flags_applies_everywhere() -> None:
    assert applies_to(EVERYWHERE, OperatorContext(line_id=1))
    assert applies_to(EVERYWHERE, OperatorContext(line_id=2, component_id=21, model_id=200, variant_id=202))


def test_problem_applies_only_to_the_flagged_lines() -> None:
    flags = scope(lines={1})

    assert applies_to(flags, OperatorContext(line_id=1))
    assert not applies_to(flags, OperatorContext(line_id=2))
    # The component chosen does not reopen a line that is not flagged.
    assert not applies_to(flags, OperatorContext(line_id=2, component_id=21))


# --- Components -----------------------------------------------------------------------------


def test_flagged_line_without_components_applies_to_every_component_of_the_line() -> None:
    flags = scope(lines={1})

    assert applies_to(flags, OperatorContext(line_id=1, component_id=11))
    assert applies_to(flags, OperatorContext(line_id=1, component_id=12))


def test_flagged_components_restrict_their_line_only() -> None:
    # Line 1 limited to component 11; line 2 flagged as a whole.
    flags = scope(lines={1, 2}, components={1: {11}})

    assert applies_to(flags, OperatorContext(line_id=1, component_id=11))
    assert not applies_to(flags, OperatorContext(line_id=1, component_id=12))
    assert applies_to(flags, OperatorContext(line_id=2, component_id=22))


def test_no_component_chosen_means_every_component() -> None:
    flags = scope(lines={1}, components={1: {11}})

    assert applies_to(flags, OperatorContext(line_id=1))


def test_component_flags_without_any_component_chosen_on_other_lines_do_not_leak() -> None:
    flags = scope(lines={1}, components={1: {11}})

    assert not applies_to(flags, OperatorContext(line_id=2))


# --- Models and variants --------------------------------------------------------------------


def test_no_model_chosen_means_every_model() -> None:
    flags = scope(models={100}, variants={201: 200})

    assert applies_to(flags, OperatorContext(line_id=1))


def test_problem_without_model_flags_applies_to_every_model_and_variant() -> None:
    flags = scope(lines={1})

    assert applies_to(flags, OperatorContext(line_id=1, model_id=200, variant_id=201))


def test_flag_on_the_model_name_covers_all_its_variants() -> None:
    flags = scope(models={100})

    assert applies_to(flags, OperatorContext(line_id=1, model_id=100))
    assert applies_to(flags, OperatorContext(line_id=1, model_id=100, variant_id=101))
    assert applies_to(flags, OperatorContext(line_id=1, model_id=100, variant_id=102))
    assert not applies_to(flags, OperatorContext(line_id=1, model_id=200, variant_id=201))


def test_flag_on_a_variant_covers_only_that_variant() -> None:
    flags = scope(variants={101: 100})

    assert applies_to(flags, OperatorContext(line_id=1, model_id=100, variant_id=101))
    assert not applies_to(flags, OperatorContext(line_id=1, model_id=100, variant_id=102))
    assert not applies_to(flags, OperatorContext(line_id=1, model_id=200, variant_id=201))


def test_model_chosen_without_variant_matches_a_flag_on_one_of_its_variants() -> None:
    # The operator does not know the variant: a problem of one of them may be the one.
    flags = scope(variants={101: 100})

    assert applies_to(flags, OperatorContext(line_id=1, model_id=100))
    assert not applies_to(flags, OperatorContext(line_id=1, model_id=200))


def test_model_and_variant_flags_add_up() -> None:
    flags = scope(models={100}, variants={201: 200})

    assert applies_to(flags, OperatorContext(line_id=1, model_id=100, variant_id=102))
    assert applies_to(flags, OperatorContext(line_id=1, model_id=200, variant_id=201))
    assert not applies_to(flags, OperatorContext(line_id=1, model_id=200, variant_id=202))


# --- Every condition at once ----------------------------------------------------------------


def test_every_condition_must_hold() -> None:
    flags = scope(lines={1}, components={1: {11}}, models={100})

    assert applies_to(flags, OperatorContext(line_id=1, component_id=11, model_id=100, variant_id=101))
    assert not applies_to(flags, OperatorContext(line_id=1, component_id=12, model_id=100))
    assert not applies_to(flags, OperatorContext(line_id=1, component_id=11, model_id=200))
    assert not applies_to(flags, OperatorContext(line_id=2, model_id=100))


# --- Invalid input --------------------------------------------------------------------------


def test_variant_without_its_model_is_refused() -> None:
    # The interface always picks the model first: a variant alone is a programming error.
    with pytest.raises(ValueError, match="model"):
        OperatorContext(line_id=1, variant_id=101)


def test_component_flags_on_a_line_that_is_not_flagged_are_refused() -> None:
    # The database forbids it (composite FK on problem_lines): the scope must never hold it.
    with pytest.raises(ValueError, match="line"):
        scope(lines={2}, components={1: {11}})
