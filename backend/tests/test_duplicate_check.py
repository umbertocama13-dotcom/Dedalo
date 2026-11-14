"""Near-duplicate symptoms of a CSV import (point 1.8), without a database.

FakeEmbedder's "fixed" vectors set the exact cosine similarity of each pair.
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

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

    assert (warning.line, warning.similar_to, warning.source, warning.similarity) == (2, A, "diagnosis:7", 0.96)


def test_rows_of_the_same_file_are_compared_with_each_other() -> None:
    warnings = find_near_duplicates(cache(), [(2, A), (3, A_VARIANT)], [], threshold=0.9)

    assert [(w.line, w.source) for w in warnings] == [(2, "file:3"), (3, "file:2")]


def test_the_same_wording_is_never_flagged() -> None:
    # Same symptom on several rows = alternative causes: that is what the expert wants.
    assert find_near_duplicates(cache(), [(2, A_SAME)], [(7, A)], threshold=0.5) == []


def test_below_the_threshold_nothing_is_flagged() -> None:
    assert find_near_duplicates(cache(), [(2, A_VARIANT), (3, B)], [(7, A)], threshold=0.97) == []


def test_import_preview_reports_warnings_without_blocking(
    app: FastAPI, client: TestClient, expert_headers: dict[str, str]
) -> None:
    # Seed diagnostic 1 is a generic conveyor symptom; the file repeats it with a small change.
    seeded = client.get("/diagnostics/1", headers=expert_headers).json()["symptom_description"]
    header = "id;family_name;phase_number;phase_name;symptom_description;affected_component;probable_cause;recommended_solution"
    line = f";;;;{seeded} spesso;Nastro;Causa.;Soluzione."
    files = {"file": ("kb.csv", f"{header}\r\n{line}".encode(), "text/csv")}

    # The bag-of-words fake embedder gives these two texts a similarity below the real
    # default (0.92): the threshold logic is covered above with exact vectors.
    original = app.state.settings
    app.state.settings = original.model_copy(update={"import_duplicate_threshold": 0.8})
    try:
        preview = client.post("/diagnostics/import?dry_run=true", files=files, headers=expert_headers).json()
        applied = client.post("/diagnostics/import?dry_run=false", files=files, headers=expert_headers).json()
    finally:
        app.state.settings = original

    assert (preview["errors"], preview["to_create"]) == ([], 1)
    assert "diagnosis:1" in [w["source"] for w in preview["warnings"]]
    assert applied["applied"] is True
