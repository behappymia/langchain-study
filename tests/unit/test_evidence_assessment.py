"""Evidence sufficiency rule tests."""

from app.domain.models import RetrievedChunk
from app.services.retrieval import assess_evidence


def test_assess_evidence_rejects_too_few_results() -> None:
    assessment = assess_evidence([], min_results=1, max_distance=None)

    assert assessment.sufficient is False
    assert assessment.result_count == 0
    assert "at least 1" in assessment.reason


def test_assess_evidence_rejects_weak_best_distance() -> None:
    assessment = assess_evidence(
        [_chunk(distance=1.2)],
        min_results=1,
        max_distance=1.0,
    )

    assert assessment.sufficient is False
    assert assessment.best_distance == 1.2
    assert "exceeds" in assessment.reason


def test_assess_evidence_accepts_minimum_rules() -> None:
    assessment = assess_evidence(
        [_chunk(distance=0.2), _chunk(distance=0.4)],
        min_results=2,
        max_distance=0.5,
    )

    assert assessment.sufficient is True
    assert assessment.best_distance == 0.2


def _chunk(*, distance: float) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"chunk-{distance}",
        content="evidence",
        document_id="doc-a",
        file_name="guide.md",
        chunk_index=0,
        content_sha256="sha256",
        distance=distance,
    )
