import logging
import re
from dataclasses import dataclass

from db import get_conn
from requirements_store import StoredRequirement, _row_to_stored
from section_utils import is_plausible_section, section_prefixes

logger = logging.getLogger(__name__)

CITATION_PATTERN = re.compile(
    r"^(.+?)\s+(\d+(?:\.\d+)+)$"
)


@dataclass
class ParsedCitation:
    standard: str
    section_ref: str
    label: str


@dataclass
class CitationMatch:
    citation: str
    requirement_id: str
    matched_section: str
    page: int
    source_standard: str
    valid: bool
    match_type: str = "exact"
    chunk_id: str = ""


def parse_citation(citation: str) -> ParsedCitation | None:
    citation = citation.strip()
    match = CITATION_PATTERN.match(citation)
    if not match:
        return None
    standard = match.group(1).strip()
    section_ref = match.group(2).strip()
    if not is_plausible_section(section_ref):
        logger.warning("Citation rejected implausible section: %s", citation)
        return None
    return ParsedCitation(standard=standard, section_ref=section_ref, label=citation)


def _resolve_standard_name(standard_query: str) -> str | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT DISTINCT source_standard FROM requirements
            WHERE source_standard LIKE ?
            LIMIT 1
            """,
            (f"%{standard_query.strip()}%",),
        ).fetchone()
    return row["source_standard"] if row else None


def _log_match(requested: str, match: CitationMatch) -> None:
    logger.info(
        "Citation generated: %s | Matched section: %s | Requirement ID: %s | Page: %s | Match type: %s",
        requested,
        match.matched_section or "—",
        match.requirement_id or "—",
        match.page or "—",
        match.match_type,
    )


def _requirement_to_match(req: StoredRequirement, requested: str, match_type: str) -> CitationMatch:
    matched = req.subsection or req.section
    return CitationMatch(
        citation=requested,
        requirement_id=req.requirement_id,
        matched_section=matched,
        page=req.page,
        source_standard=req.source_standard,
        valid=True,
        match_type=match_type,
        chunk_id=req.requirement_id,
    )


def _lookup_requirement_exact(standard: str, section_ref: str) -> StoredRequirement | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT * FROM requirements
            WHERE source_standard LIKE ?
              AND (subsection = ? OR section = ?)
            ORDER BY
              CASE WHEN subsection = ? THEN 0 WHEN section = ? THEN 1 ELSE 2 END,
              page
            LIMIT 1
            """,
            (f"%{standard}%", section_ref, section_ref, section_ref, section_ref),
        ).fetchone()
    return _row_to_stored(row) if row else None


def _lookup_requirement_prefix(standard: str, section_ref: str) -> StoredRequirement | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT * FROM requirements
            WHERE source_standard LIKE ?
              AND (subsection LIKE ? OR section LIKE ?)
            ORDER BY length(subsection) DESC, page
            LIMIT 1
            """,
            (f"%{standard}%", f"{section_ref}%", f"{section_ref}%"),
        ).fetchone()
    return _row_to_stored(row) if row else None


def _lookup_section_index(standard: str, section_ref: str) -> dict | None:
    try:
        with get_conn() as conn:
            row = conn.execute(
                """
                SELECT * FROM sections
                WHERE standard LIKE ?
                  AND (subsection = ? OR section = ? OR subsection LIKE ? OR section LIKE ?)
                ORDER BY
                  CASE WHEN subsection = ? THEN 0 WHEN section = ? THEN 1 ELSE 2 END,
                  length(subsection) DESC,
                  page
                LIMIT 1
                """,
                (
                    f"%{standard}%",
                    section_ref,
                    section_ref,
                    f"{section_ref}%",
                    f"{section_ref}%",
                    section_ref,
                    section_ref,
                ),
            ).fetchone()
        return dict(row) if row else None
    except Exception:
        return None


def resolve_citation(citation: str) -> CitationMatch:
    requested = citation.strip()
    parsed = parse_citation(requested)
    if not parsed:
        invalid = CitationMatch(
            citation=requested,
            requirement_id="",
            matched_section="",
            page=0,
            source_standard="",
            valid=False,
            match_type="invalid",
        )
        logger.info("Citation unavailable: %s (invalid format or implausible section)", requested)
        return invalid

    resolved_std = _resolve_standard_name(parsed.standard) or parsed.standard

    for prefix in section_prefixes(parsed.section_ref):
        req = _lookup_requirement_exact(resolved_std, prefix)
        if req:
            match = _requirement_to_match(
                req,
                requested,
                "exact" if prefix == parsed.section_ref else "fuzzy",
            )
            _log_match(requested, match)
            return match

        req = _lookup_requirement_prefix(resolved_std, prefix)
        if req:
            match = _requirement_to_match(req, requested, "prefix")
            _log_match(requested, match)
            return match

        section_row = _lookup_section_index(resolved_std, prefix)
        if section_row:
            match = CitationMatch(
                citation=requested,
                requirement_id=section_row["section_id"],
                matched_section=section_row["subsection"] or section_row["section"],
                page=int(section_row["page"] or 0),
                source_standard=section_row["standard"],
                valid=True,
                match_type="section_index",
                chunk_id=section_row["section_id"],
            )
            _log_match(requested, match)
            return match

    invalid = CitationMatch(
        citation=requested,
        requirement_id="",
        matched_section="",
        page=0,
        source_standard=resolved_std,
        valid=False,
        match_type="not_found",
    )
    logger.info("Citation unavailable: %s (no match in indexed content)", requested)
    return invalid


def validate_citation(citation: str) -> CitationMatch:
    return resolve_citation(citation)


def citation_from_requirement(req: StoredRequirement) -> CitationMatch:
    section = req.subsection or req.section
    label = f"{req.source_standard} {section}" if section else req.source_standard
    match = _requirement_to_match(req, label, "requirement_id")
    _log_match(label, match)
    return match


def citations_for_requirement_ids(
    requirement_ids: list[str],
    by_id: dict[str, StoredRequirement],
) -> list[CitationMatch]:
    seen: set[str] = set()
    results: list[CitationMatch] = []
    for rid in requirement_ids:
        if rid in seen or rid not in by_id:
            continue
        seen.add(rid)
        results.append(citation_from_requirement(by_id[rid]))
    return results
