"""Quality of the real embedding model on the operator queries about the sample problems.

Slow (loads the model) and marked "model": skip with pytest -m "not model". Both backends are
checked: sentence-transformers (development) and the ONNX export used by the desktop app;
ONNX tests are skipped until scripts/export_onnx_model.py is run.

The queries (tests/fixtures/problem_queries.json) run on a temporary SQLite database loaded
with the sample data, through the same context filter as the chat. The minimums are slightly
below the values measured with scripts/evaluate_matching.py on 03/12/2026 (recall 34/34,
top1 33/34), so a change that makes matching clearly worse fails here.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine

from app.config import Settings, get_settings
from app.services.embeddings.base import Embedder
from app.services.embeddings.embedding_cache import EmbeddingCache
from app.services.embeddings.factory import create_embedder
from app.services.matching.base import MatchCandidate, MatchResult
from app.services.matching.semantic_matcher import SemanticMatcher
from scripts.evaluate_matching import build_sample_database, load_candidates

pytestmark = pytest.mark.model

FIXTURE = Path(__file__).parent / "fixtures" / "problem_queries.json"
# Cases with "known_limit" document a measured failure: they are skipped, not hidden.
CASES = [case for case in json.loads(FIXTURE.read_text(encoding="utf-8"))["queries"] if "known_limit" not in case]

Outcome = tuple[dict[str, Any], list[MatchResult]]


@pytest.fixture(scope="module")
def sample_engine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Engine]:
    engine = build_sample_database(tmp_path_factory.mktemp("samples") / "sample.db")
    yield engine
    engine.dispose()


@pytest.fixture(scope="module")
def candidates(sample_engine: Engine) -> dict[str, list[MatchCandidate]]:
    return load_candidates(sample_engine, CASES)


@pytest.fixture(scope="module", params=["sentence-transformers", "onnx"])
def embedder(request: pytest.FixtureRequest) -> Embedder:
    settings = get_settings()
    if request.param == "onnx" and not (Path(settings.onnx_model_dir) / "model.onnx").is_file():
        pytest.skip("ONNX model not exported: run scripts/export_onnx_model.py")
    return create_embedder(settings.model_copy(update={"embedding_backend": request.param}))


@pytest.fixture
def outcomes(settings: Settings, embedder: Embedder, candidates: dict[str, list[MatchCandidate]]) -> list[Outcome]:
    """Runs every query with the configured matcher settings (the ones the chat uses)."""
    matcher = SemanticMatcher(
        EmbeddingCache(embedder),
        threshold=settings.semantic_recall_threshold,
        max_results=settings.max_candidates,
        use_fuzzy=settings.semantic_use_fuzzy,
    )
    return [(case, matcher.match(case["query"], candidates[case["id"]])) for case in CASES]


def ids(results: list[MatchResult]) -> list[int]:
    return [result.candidate.diagnostic_id for result in results]


def of_kind(outcomes: list[Outcome], kind: str) -> list[Outcome]:
    return [outcome for outcome in outcomes if outcome[0]["kind"] == kind]


def test_paraphrases_find_the_expected_problem(outcomes: list[Outcome]) -> None:
    matches = of_kind(outcomes, "match")
    found = [case["id"] for case, results in matches if set(case["expected"]) & set(ids(results))]
    first = [case["id"] for case, results in matches if results and results[0].candidate.diagnostic_id in case["expected"]]

    assert len(matches) == 34
    assert len(found) >= 33, f"missed: {sorted({case['id'] for case, _ in matches} - set(found))}"
    assert len(first) >= 31


def test_unrelated_queries_and_other_lines_never_look_certain(outcomes: list[Outcome], settings: Settings) -> None:
    for case, results in of_kind(outcomes, "no_match"):
        assert not results or results[0].score < settings.semantic_match_threshold, case["query"]


def test_negated_queries_never_return_the_opposite_problem(outcomes: list[Outcome]) -> None:
    negations = of_kind(outcomes, "negation")

    assert len(negations) == 3  # the fourth is a known limit (see the fixture)
    for case, results in negations:
        assert not set(case["forbidden"]) & set(ids(results)), case["query"]
