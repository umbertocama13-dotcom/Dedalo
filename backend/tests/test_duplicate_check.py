"""Near-duplicate problem descriptions of a CSV import, without a database.

FakeEmbedder's "fixed" vectors set the exact cosine similarity of each pair.
"""

from app.services.duplicate_check import find_near_duplicates
from app.services.embeddings.embedding_cache import EmbeddingCache
from tests.fake_embedder import FakeEmbedder

A = "Il nastro si ferma"
A_VARIANT = "Il nastro si ferma spesso"
A_SAME = "  il NASTRO si   ferma "
B = "La pinza non chiude"


def cache() -> EmbeddingCache:
    # A and its variant: cosine 0.96; A and B: 0.
    vectors = {A: [1.0, 0.0], A_VARIANT: [0.96, 0.28], A_SAME: [1.0, 0.0], B: [0.0, 1.0]}
    return EmbeddingCache(FakeEmbedder(fixed=vectors))


def test_a_similar_but_different_wording_is_flagged_against_the_knowledge_base() -> None:
    [warning] = find_near_duplicates(cache(), [(2, A_VARIANT)], [(7, A)], threshold=0.9)

    assert (warning.line, warning.similar_to, warning.source, warning.similarity) == (2, A, "problem:7", 0.96)


def test_rows_of_the_same_file_are_compared_with_each_other() -> None:
    warnings = find_near_duplicates(cache(), [(2, A), (3, A_VARIANT)], [], threshold=0.9)

    assert [(w.line, w.source) for w in warnings] == [(2, "file:3"), (3, "file:2")]


def test_the_same_wording_is_never_flagged() -> None:
    # Differences of case and spaces only: the same text, not a near duplicate.
    assert find_near_duplicates(cache(), [(2, A_SAME)], [(7, A)], threshold=0.5) == []


def test_below_the_threshold_nothing_is_flagged() -> None:
    assert find_near_duplicates(cache(), [(2, A_VARIANT), (3, B)], [(7, A)], threshold=0.97) == []
