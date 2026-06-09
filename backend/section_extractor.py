import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import fitz

from section_utils import is_plausible_section
from requirement_extractor import standard_name_from_filename

SECTION_HEADING = re.compile(
    r"^(\d+(?:\.\d+)+)\s+(.{3,200})$"
)


@dataclass
class SectionRecord:
    section_id: str
    standard: str
    chapter: str
    section: str
    subsection: str
    page: int
    text: str
    source_file: str


def _parse_hierarchy(section_ref: str) -> tuple[str, str, str]:
    if not section_ref:
        return "", "", ""
    parts = section_ref.split(".")
    chapter = parts[0]
    section = ".".join(parts[:2]) if len(parts) >= 2 else chapter
    return chapter, section, section_ref


def _make_section_id(standard: str, section_ref: str, page: int) -> str:
    raw = f"{standard}|{section_ref}|{page}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def extract_sections_from_pdf(pdf_path: Path) -> list[SectionRecord]:
    doc = fitz.open(pdf_path)
    source_file = pdf_path.name
    standard = standard_name_from_filename(source_file)
    records: list[SectionRecord] = []
    current_ref = ""
    current_title = ""
    current_lines: list[str] = []

    def flush(page_num: int) -> None:
        nonlocal current_ref, current_title, current_lines
        if not current_ref or not is_plausible_section(current_ref):
            current_lines = []
            return
        chapter, section, subsection = _parse_hierarchy(current_ref)
        body = "\n".join(current_lines).strip()
        if not body and current_title:
            body = current_title
        records.append(
            SectionRecord(
                section_id=_make_section_id(standard, current_ref, page_num),
                standard=standard,
                chapter=chapter,
                section=section,
                subsection=subsection,
                page=page_num,
                text=body[:8000],
                source_file=source_file,
            )
        )
        current_lines = []

    for page_index in range(len(doc)):
        page_num = page_index + 1
        text = doc[page_index].get_text("text")
        if not text.strip():
            continue

        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            heading = SECTION_HEADING.match(stripped)
            if heading:
                flush(page_num)
                current_ref = heading.group(1)
                current_title = heading.group(2).strip()
                current_lines = [stripped]
                continue
            if current_ref:
                current_lines.append(stripped)

        flush(page_num)
        current_ref = ""
        current_title = ""
        current_lines = []

    doc.close()

    seen: set[str] = set()
    unique: list[SectionRecord] = []
    for record in records:
        key = f"{record.subsection}|{record.page}"
        if key in seen:
            continue
        seen.add(key)
        unique.append(record)
    return unique
