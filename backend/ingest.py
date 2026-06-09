import hashlib
from dataclasses import dataclass
from pathlib import Path

import fitz
import tiktoken
from openai import OpenAI

from config import settings
from embeddings import embed_texts
from requirement_extractor import extract_requirements_from_pdf
from requirements_store import (
    clear_requirements,
    get_requirement_count,
    index_requirements_in_chroma,
    init_requirements_table,
    save_requirements,
)
from section_extractor import extract_sections_from_pdf
from sections_store import clear_sections, init_sections_table, save_sections, get_section_count


@dataclass
class TextChunk:
    chunk_id: str
    text: str
    source: str
    page: int
    section: str


def _encoding():
    return tiktoken.get_encoding("cl100k_base")


def _chunk_page_text(text: str, source: str, page: int, section: str) -> list[TextChunk]:
    enc = _encoding()
    tokens = enc.encode(text)
    size = settings.chunk_size_tokens
    overlap = settings.chunk_overlap_tokens
    chunks: list[TextChunk] = []
    start = 0
    part = 0

    while start < len(tokens):
        end = min(start + size, len(tokens))
        chunk_text = enc.decode(tokens[start:end]).strip()
        if chunk_text:
            raw_id = f"{source}|{page}|{part}|{chunk_text[:80]}"
            chunk_id = hashlib.sha256(raw_id.encode()).hexdigest()[:16]
            chunks.append(
                TextChunk(
                    chunk_id=chunk_id,
                    text=chunk_text,
                    source=source,
                    page=page,
                    section=section,
                )
            )
            part += 1
        if end >= len(tokens):
            break
        start += size - overlap

    return chunks


def extract_pdf_chunks(pdf_path: Path) -> list[TextChunk]:
    doc = fitz.open(pdf_path)
    source = pdf_path.name
    all_chunks: list[TextChunk] = []

    for page_index in range(len(doc)):
        page = doc[page_index]
        text = page.get_text("text").strip()
        if not text:
            continue
        page_num = page_index + 1
        section = _guess_section(text)
        all_chunks.extend(_chunk_page_text(text, source, page_num, section))

    doc.close()
    return all_chunks


def _guess_section(text: str) -> str:
    for line in text.splitlines()[:8]:
        cleaned = line.strip()
        if cleaned and len(cleaned) < 120:
            return cleaned
    return ""


def collect_pdf_files() -> list[Path]:
    settings.standards_dir.mkdir(parents=True, exist_ok=True)
    return sorted(settings.standards_dir.glob("*.pdf"))


def build_index(client: OpenAI | None = None) -> dict:
    import chromadb

    client = client or OpenAI(api_key=settings.openai_api_key)
    pdf_files = collect_pdf_files()
    if not pdf_files:
        return {
            "pdf_count": 0,
            "chunk_count": 0,
            "requirement_count": 0,
            "message": "No PDF files found in standards/",
        }

    all_chunks: list[TextChunk] = []
    all_requirements = []
    all_sections = []
    for pdf_path in pdf_files:
        all_chunks.extend(extract_pdf_chunks(pdf_path))
        all_requirements.extend(extract_requirements_from_pdf(pdf_path))
        all_sections.extend(extract_sections_from_pdf(pdf_path))

    init_requirements_table()
    init_sections_table()
    clear_requirements()
    clear_sections()
    save_requirements(all_requirements)
    save_sections(all_sections)
    index_requirements_in_chroma(all_requirements, client)

    if not all_chunks and not all_requirements:
        return {
            "pdf_count": len(pdf_files),
            "chunk_count": 0,
            "requirement_count": 0,
            "message": "PDFs found but no extractable text or requirements.",
        }

    settings.chroma_dir.mkdir(parents=True, exist_ok=True)
    chroma = chromadb.PersistentClient(path=str(settings.chroma_dir))

    try:
        chroma.delete_collection(settings.chroma_collection)
    except Exception:
        pass

    if all_chunks:
        collection = chroma.create_collection(
            name=settings.chroma_collection,
            metadata={"hnsw:space": "cosine"},
        )
        batch_size = 64
        for i in range(0, len(all_chunks), batch_size):
            batch = all_chunks[i : i + batch_size]
            embeddings = embed_texts(client, [c.text for c in batch])
            collection.add(
                ids=[c.chunk_id for c in batch],
                embeddings=embeddings,
                documents=[c.text for c in batch],
                metadatas=[
                    {
                        "source": c.source,
                        "page": c.page,
                        "section": c.section,
                        "chunk_id": c.chunk_id,
                    }
                    for c in batch
                ],
            )

    req_count = get_requirement_count()
    section_count = get_section_count()
    return {
        "pdf_count": len(pdf_files),
        "chunk_count": len(all_chunks),
        "requirement_count": req_count,
        "section_count": section_count,
        "message": (
            f"Indexed {req_count} requirements, {section_count} sections, "
            f"and {len(all_chunks)} chunks from {len(pdf_files)} PDF(s)."
        ),
    }
