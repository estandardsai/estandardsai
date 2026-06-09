import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import fitz

from engineering_categories import classify_category
from section_utils import is_plausible_section

NORMATIVE_PATTERN = re.compile(
    r"\b("
    r"shall not|shall be|shall include|shall comply|shall|"
    r"must not|must|"
    r"is required|are required|required to|required"
    r")\b",
    re.IGNORECASE,
)

REFERENCE_PATTERN = re.compile(
    r"\b("
    r"UL(?:\s+Standard)?\s*\d+[A-Z]?(?:\.\d+)*|"
    r"NFPA\s*\d+(?:\.\d+)*|"
    r"ANSI(?:\/[A-Z0-9.]+)?|"
    r"IEEE\s*\d+(?:\.\d+)*"
    r")\b",
    re.IGNORECASE,
)

SECTION_HEADING = re.compile(
    r"^(\d+(?:\.\d+)+)\s+(.{3,120})$"
)


@dataclass
class RequirementRecord:
    requirement_id: str
    requirement_text: str
    source_standard: str
    section: str
    subsection: str
    requirement_type: str
    referenced_standards: list[str] = field(default_factory=list)
    applicability: str = ""
    category: str = "Applicability"
    source_file: str = ""
    page: int = 0


def standard_name_from_filename(filename: str) -> str:
    stem = Path(filename).stem.replace("_", " ")
    stem = re.sub(r"\s+V\d{4}$", "", stem, flags=re.IGNORECASE)
    stem = re.sub(r"\s+\d{4}$", "", stem)
    return re.sub(r"\s+", " ", stem).strip()


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.;])\s+", text)
    return [p.strip() for p in parts if p.strip()]


def _parse_section_parts(section_ref: str) -> tuple[str, str]:
    if not section_ref:
        return "", ""
    parts = section_ref.split(".")
    if len(parts) <= 1:
        return section_ref, ""
    return ".".join(parts[:2]), section_ref


def _extract_references(text: str) -> list[str]:
    refs = REFERENCE_PATTERN.findall(text)
    normalized: list[str] = []
    for ref in refs:
        clean = re.sub(r"\s+", " ", ref.strip())
        if clean.upper() not in {r.upper() for r in normalized}:
            normalized.append(clean)
    return normalized


def _requirement_type(text: str) -> str:
    lower = text.lower()
    for keyword in (
        "shall not",
        "shall be",
        "shall include",
        "shall comply",
        "shall",
        "must not",
        "must",
        "is required",
        "are required",
        "required to",
        "required",
    ):
        if keyword in lower:
            return keyword.upper()
    return "REQUIRED"


def _make_id(source_standard: str, page: int, text: str) -> str:
    raw = f"{source_standard}|{page}|{text[:120]}"
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def extract_requirements_from_pdf(pdf_path: Path) -> list[RequirementRecord]:
    doc = fitz.open(pdf_path)
    source_file = pdf_path.name
    source_standard = standard_name_from_filename(source_file)
    records: list[RequirementRecord] = []
    current_section = ""
    current_subsection = ""

    for page_index in range(len(doc)):
        page = doc[page_index]
        page_num = page_index + 1
        text = page.get_text("text")
        if not text.strip():
            continue

        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            heading = SECTION_HEADING.match(stripped)
            if heading:
                ref = heading.group(1)
                if is_plausible_section(ref):
                    current_section, current_subsection = _parse_section_parts(ref)
                continue

            if not NORMATIVE_PATTERN.search(stripped):
                continue

            for sentence in _split_sentences(stripped):
                if not NORMATIVE_PATTERN.search(sentence):
                    continue
                if len(sentence) < 20:
                    continue

                req_type = _requirement_type(sentence)
                refs = _extract_references(sentence)
                category = classify_category(sentence, current_section)
                req_id = _make_id(source_standard, page_num, sentence)

                records.append(
                    RequirementRecord(
                        requirement_id=req_id,
                        requirement_text=sentence.strip(),
                        source_standard=source_standard,
                        section=current_section,
                        subsection=current_subsection,
                        requirement_type=req_type,
                        referenced_standards=refs,
                        applicability=source_standard,
                        category=category,
                        source_file=source_file,
                        page=page_num,
                    )
                )

    doc.close()

    seen: set[str] = set()
    unique: list[RequirementRecord] = []
    for record in records:
        if record.requirement_id in seen:
            continue
        seen.add(record.requirement_id)
        unique.append(record)
    return unique


def references_to_json(refs: list[str]) -> str:
    return json.dumps(refs)
