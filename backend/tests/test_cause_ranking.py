"""Order of the causes of a problem: how often they solved it, then the order they were written in."""

from app.services.cause_ranking import Cause, RankedCause, Solution, rank_causes


def cause(position: int, *solution_positions: int) -> Cause:
    return Cause(
        position=position,
        description=f"Causa {position}",
        solutions=tuple(Solution(position=p, description=f"Soluzione {position}{p}") for p in solution_positions),
    )


def positions(ranked: list[RankedCause]) -> list[int]:
    return [item.cause.position for item in ranked]


def test_without_statistics_causes_keep_the_written_order() -> None:
    causes = [cause(1, 1), cause(2, 1), cause(3, 1)]

    assert positions(rank_causes(causes, {})) == [1, 2, 3]


def test_causes_that_solved_more_often_come_first() -> None:
    causes = [cause(1, 1), cause(2, 1), cause(3, 1)]

    ranked = rank_causes(causes, {3: 5, 2: 1})

    assert positions(ranked) == [3, 2, 1]
    assert [item.resolved_count for item in ranked] == [5, 1, 0]


def test_ties_keep_the_written_order() -> None:
    causes = [cause(1, 1), cause(2, 1), cause(3, 1)]

    assert positions(rank_causes(causes, {1: 2, 3: 2})) == [1, 3, 2]


def test_input_order_does_not_matter() -> None:
    # The repository may return the rows in any order: the cause number decides.
    assert positions(rank_causes([cause(3, 1), cause(1, 1), cause(2, 1)], {})) == [1, 2, 3]


def test_solutions_always_keep_the_written_order() -> None:
    ranked = rank_causes([Cause(position=1, description="c", solutions=(Solution(2, "b"), Solution(1, "a")))], {})

    assert [solution.position for solution in ranked[0].cause.solutions] == [1, 2]


def test_statistics_of_a_cause_that_no_longer_exists_are_ignored() -> None:
    # A cause removed from the problem may still have counts in the log.
    ranked = rank_causes([cause(1, 1)], {4: 10})

    assert positions(ranked) == [1]
    assert ranked[0].resolved_count == 0


def test_problem_without_causes_gives_an_empty_list() -> None:
    assert rank_causes([], {1: 3}) == []
