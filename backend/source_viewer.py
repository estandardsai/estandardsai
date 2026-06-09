import logging

from citation_resolver import CitationMatch, citation_from_requirement, resolve_citation
from config import settings
from models import RequirementSourceResponse, SourceCitation, SourceLookupResponse
from requirements_store import StoredRequirement, get_requirement_by_id
from sections_store import get_section_by_id

logger = logging.getLogger(__name__)


def extract_page_text(source_file: str, page: int) -> str:
    if not source_file or page < 1:
        return ""
    pdf_path = settings.standards_dir / source_file
    if not pdf_path.exists():
        return ""
    import fitz

    doc = fitz.open(pdf_path)
    try:
        if page > len(doc):
            return ""
        return doc[page - 1].get_text("text").strip()
    finally:
        doc.close()


def _highlight_context(page_text: str, requirement_text: str) -> str:
    if not page_text or not requirement_text:
        return page_text
    needle = requirement_text.strip()
    if len(needle) < 20:
        return page_text
    idx = page_text.find(needle[:80])
    if idx == -1:
        idx = page_text.lower().find(needle[:80].lower())
    if idx == -1:
        return page_text
    start = max(0, idx - 400)
    end = min(len(page_text), idx + len(needle) + 400)
    excerpt = page_text[start:end]
    if start > 0:
        excerpt = "…" + excerpt
    if end < len(page_text):
        excerpt = excerpt + "…"
    return excerpt


def match_to_citation_model(match: CitationMatch) -> SourceCitation:
    return SourceCitation(
        label=match.citation,
        requirement_id=match.requirement_id,
        valid=match.valid,
        matched_section=match.matched_section,
        page=match.page,
        match_type=match.match_type,
    )


def build_source_response(req: StoredRequirement) -> RequirementSourceResponse:
    page_text = extract_page_text(req.source_file, req.page)
    section = req.subsection or req.section or "—"
    citation = f"{req.source_standard} {section}" if section != "—" else req.source_standard

    return RequirementSourceResponse(
        requirement_id=req.requirement_id,
        citation=citation,
        requirement_text=req.requirement_text,
        source_standard=req.source_standard,
        section=req.section,
        subsection=req.subsection,
        page=req.page,
        source_file=req.source_file,
        page_text=page_text,
        page_excerpt=_highlight_context(page_text, req.requirement_text),
        requirement_type=req.requirement_type,
        matched_section=section if section != "—" else "",
        match_type="requirement_id",
        available=True,
    )


def build_section_source_response(section: dict) -> RequirementSourceResponse:
    page_text = extract_page_text(section["source_file"], int(section["page"] or 0))
    matched = section["subsection"] or section["section"] or "—"
    citation = (
        f"{section['standard']} {matched}" if matched != "—" else section["standard"]
    )
    return RequirementSourceResponse(
        requirement_id=section["section_id"],
        citation=citation,
        requirement_text=section["text"] or "",
        source_standard=section["standard"],
        section=section["section"] or "",
        subsection=section["subsection"] or "",
        page=int(section["page"] or 0),
        source_file=section["source_file"] or "",
        page_text=page_text,
        page_excerpt=page_text,
        requirement_type="",
        matched_section=matched if matched != "—" else "",
        match_type="section_index",
        available=True,
    )


def get_source_by_requirement_id(requirement_id: str) -> RequirementSourceResponse | None:
    req = get_requirement_by_id(requirement_id)
    if req:
        return build_source_response(req)
    section = get_section_by_id(requirement_id)
    if section:
        return build_section_source_response(section)
    return None


def lookup_citation(citation: str) -> SourceLookupResponse:
    match = resolve_citation(citation)
    if not match.valid:
        return SourceLookupResponse(
            citation=citation,
            sources=[],
            available=False,
            matched_section="",
            match_type=match.match_type,
            message="Citation unavailable",
        )

    sources: list[RequirementSourceResponse] = []
    if match.requirement_id:
        source = get_source_by_requirement_id(match.requirement_id)
        if source:
            source.matched_section = match.matched_section
            source.match_type = match.match_type
            sources.append(source)

    if not sources:
        return SourceLookupResponse(
            citation=citation,
            sources=[],
            available=False,
            matched_section=match.matched_section,
            match_type=match.match_type,
            message="Citation unavailable",
        )

    return SourceLookupResponse(
        citation=citation,
        sources=sources,
        available=True,
        matched_section=match.matched_section,
        match_type=match.match_type,
        message="",
    )
