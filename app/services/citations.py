"""Evidence-bank construction and server-side citation validation."""

import re
from collections.abc import Sequence

from app.core.errors import CitationValidationError
from app.domain.models import (
    AnswerDraft,
    Citation,
    CitationValidationResult,
    EvidenceBank,
    RetrievedChunk,
    SourceReference,
)

_SOURCE_MARKER = re.compile(r"\[(S[1-9]\d*)\]")


class CitationService:
    def __init__(self, *, excerpt_chars: int = 400) -> None:
        self.excerpt_chars = excerpt_chars

    def create_evidence_bank(self, chunks: Sequence[RetrievedChunk]) -> EvidenceBank:
        return EvidenceBank(
            sources=tuple(
                SourceReference(source_id=f"S{index}", chunk=chunk)
                for index, chunk in enumerate(chunks, start=1)
            )
        )

    def validate(
        self,
        draft: AnswerDraft,
        evidence_bank: EvidenceBank,
        *,
        require_citations: bool = True,
    ) -> CitationValidationResult:
        allowed = {source.source_id: source for source in evidence_bank.sources}
        markers = _unique_in_order(_SOURCE_MARKER.findall(draft.answer))
        declared = _unique_in_order(draft.citation_ids)

        unknown = [source_id for source_id in [*markers, *declared] if source_id not in allowed]
        if unknown:
            raise CitationValidationError(
                f"answer contains source IDs outside the evidence bank: {', '.join(unknown)}"
            )
        if set(declared) != set(markers):
            raise CitationValidationError(
                "declared citation IDs must match the inline [S#] markers"
            )
        if require_citations and not markers:
            raise CitationValidationError("a grounded answer must contain at least one [S#] marker")

        numbering = {source_id: index for index, source_id in enumerate(markers, start=1)}
        rendered_answer = _SOURCE_MARKER.sub(
            lambda match: f"[{numbering[match.group(1)]}]",
            draft.answer,
        )
        citations = tuple(
            self._citation_from_source(numbering[source_id], allowed[source_id])
            for source_id in markers
        )
        return CitationValidationResult(answer=rendered_answer, citations=citations)

    def _citation_from_source(self, number: int, source: SourceReference) -> Citation:
        chunk = source.chunk
        excerpt = " ".join(chunk.content.split())
        if len(excerpt) > self.excerpt_chars:
            excerpt = f"{excerpt[: self.excerpt_chars - 1].rstrip()}…"
        return Citation(
            number=number,
            source_id=source.source_id,
            chunk_id=chunk.chunk_id,
            document_id=chunk.document_id,
            file_name=chunk.file_name,
            excerpt=excerpt,
            page=chunk.page,
            section=chunk.section,
            paragraph=chunk.paragraph,
        )


def _unique_in_order(values: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(values))
