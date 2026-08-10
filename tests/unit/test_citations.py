"""Citation evidence-bank and whitelist validation tests."""

import pytest

from app.core.errors import CitationValidationError
from app.domain.models import AnswerDraft, RetrievedChunk
from app.services.citations import CitationService


def test_validate_maps_short_ids_to_numbered_server_owned_citations() -> None:
    service = CitationService(excerpt_chars=24)
    bank = service.create_evidence_bank(
        [
            _chunk(
                "doc-a:0",
                "doc-a",
                "guide.md",
                "Alpha evidence is deliberately long.",
                section="Intro",
            ),
            _chunk("doc-b:0", "doc-b", "paper.pdf", "Beta evidence.", page=3),
        ]
    )

    result = service.validate(
        AnswerDraft(
            answer="Beta is documented [S2], while alpha is separate [S1]. See [S2].",
            citation_ids=("S2", "S1"),
        ),
        bank,
    )

    assert result.answer == "Beta is documented [1], while alpha is separate [2]. See [1]."
    assert [citation.source_id for citation in result.citations] == ["S2", "S1"]
    assert result.citations[0].number == 1
    assert result.citations[0].file_name == "paper.pdf"
    assert result.citations[0].page == 3
    assert result.citations[1].section == "Intro"
    assert len(result.citations[1].excerpt) == 24
    assert result.citations[1].excerpt.endswith("…")


def test_validate_rejects_source_outside_current_evidence_bank() -> None:
    service = CitationService()
    bank = service.create_evidence_bank([_chunk("doc-a:0", "doc-a", "guide.md", "Alpha")])

    with pytest.raises(CitationValidationError, match="outside the evidence bank"):
        service.validate(AnswerDraft(answer="Invented [S99]", citation_ids=("S99",)), bank)


def test_validate_rejects_declared_ids_that_do_not_match_inline_markers() -> None:
    service = CitationService()
    bank = service.create_evidence_bank([_chunk("doc-a:0", "doc-a", "guide.md", "Alpha")])

    with pytest.raises(CitationValidationError, match="must match"):
        service.validate(AnswerDraft(answer="Alpha [S1]", citation_ids=()), bank)


def test_validate_can_allow_uncited_abstention() -> None:
    service = CitationService()

    result = service.validate(
        AnswerDraft(answer="I do not have enough evidence.", citation_ids=()),
        service.create_evidence_bank([]),
        require_citations=False,
    )

    assert result.answer == "I do not have enough evidence."
    assert result.citations == ()


def _chunk(
    chunk_id: str,
    document_id: str,
    file_name: str,
    content: str,
    *,
    page: int | None = None,
    section: str | None = None,
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        content=content,
        document_id=document_id,
        file_name=file_name,
        chunk_index=0,
        content_sha256="sha256",
        distance=0.1,
        page=page,
        section=section,
    )
