"""Near-duplicate symptoms in a CSV import (point 1.8 of update.md).

"Same symptom on several rows" means alternative causes, but only if the rows use the
very same wording: two nearly identical wordings ("il nastro si ferma" / "il nastro si
ferma spesso") are two different symptoms for the chat. The preview flags such pairs as
warnings, never as errors: the expert decides.

The comparison uses the same embeddings as the matching (cosine similarity), so it also
catches paraphrases. Texts that are equal apart from case and spaces are not flagged:
that is the intended "same wording".
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from app.services.embeddings.embedding_cache import EmbeddingCache


@dataclass(frozen=True)
class NearDuplicate:
    """A file row whose symptom is very similar, but not equal, to another one."""

    line: int
    symptom: str
    similar_to: str
    # Where the similar text is: "file:<line>", or "<existing_label>:<id>" for a stored text.
    source: str
    similarity: float


def find_near_duplicates(
    cache: EmbeddingCache,
    file_rows: Sequence[tuple[int, str]],
    existing: Sequence[tuple[int, str]],
    threshold: float,
    existing_label: str = "diagnosis",
) -> list[NearDuplicate]:
    """Finds, for each file row, the most similar other symptom above the threshold.

    Args:
        cache: Embedding cache of the application (vectors are computed in one batch).
        file_rows: (line, symptom) of the rows being imported.
        existing: (diagnostic id, symptom) already in the knowledge base.
        threshold: Minimum cosine similarity (0-1) to flag a pair.
        existing_label: Prefix of the source of an existing text ("diagnosis:12", "problem:12").

    Returns:
        At most one warning per file row, in file order.
    """
    if not file_rows:
        return []
    others = [(f"{existing_label}:{diagnostic_id}", text) for diagnostic_id, text in existing]
    others += [(f"file:{line}", text) for line, text in file_rows]
    row_vectors = _normalized(cache.document_vectors([text for _, text in file_rows]))
    other_vectors = _normalized(cache.document_vectors([text for _, text in others]))
    similarities = row_vectors @ other_vectors.T

    warnings = []
    for index, (line, text) in enumerate(file_rows):
        best: tuple[float, int] | None = None
        for other_index, (source, other_text) in enumerate(others):
            if source == f"file:{line}" or _same_wording(text, other_text):
                continue
            score = float(similarities[index, other_index])
            if score >= threshold and (best is None or score > best[0]):
                best = (score, other_index)
        if best is not None:
            source, other_text = others[best[1]]
            warnings.append(NearDuplicate(line, text, other_text, source, round(best[0], 3)))
    return warnings


def _same_wording(first: str, second: str) -> bool:
    """True if the two texts differ only in case and spaces."""
    return " ".join(first.casefold().split()) == " ".join(second.casefold().split())


def _normalized(vectors: np.ndarray) -> np.ndarray:
    """Scales every row to length 1, so a dot product is the cosine similarity."""
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)
