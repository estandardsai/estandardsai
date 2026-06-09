import json
import re
from dataclasses import dataclass

import chromadb
from openai import OpenAI

from config import settings
from db import get_conn
from embeddings import embed_texts
from requirement_extractor import RequirementRecord


@dataclass
class StoredRequirement:
    req_code: str
    requirement_id: str
    requirement_text: str
    source_standard: str
    section: str
    subsection: str
    requirement_type: str
    referenced_standards: list[str]
    applicability: str
    category: str
    source_file: str
    page: int


def init_requirements_table() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS requirements (
                requirement_id TEXT PRIMARY KEY,
                req_code TEXT NOT NULL,
                requirement_text TEXT NOT NULL,
                source_standard TEXT NOT NULL,
                section TEXT,
                subsection TEXT,
                requirement_type TEXT,
                referenced_standards TEXT,
                applicability TEXT,
                category TEXT,
                source_file TEXT,
                page INTEGER,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_requirements_standard
                ON requirements(source_standard);
            CREATE INDEX IF NOT EXISTS idx_requirements_category
                ON requirements(category);
            """
        )


def clear_requirements() -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM requirements")


def save_requirements(records: list[RequirementRecord], start_index: int = 1) -> int:
    from db import _now_iso

    with get_conn() as conn:
        for i, record in enumerate(records, start=start_index):
            req_code = f"REQ-{i:03d}"
            conn.execute(
                """
                INSERT OR REPLACE INTO requirements (
                    requirement_id, req_code, requirement_text, source_standard,
                    section, subsection, requirement_type, referenced_standards,
                    applicability, category, source_file, page, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.requirement_id,
                    req_code,
                    record.requirement_text,
                    record.source_standard,
                    record.section,
                    record.subsection,
                    record.requirement_type,
                    json.dumps(record.referenced_standards),
                    record.applicability,
                    record.category,
                    record.source_file,
                    record.page,
                    _now_iso(),
                ),
            )
    return start_index + len(records) - 1


def get_requirement_count() -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) AS c FROM requirements").fetchone()
        return int(row["c"]) if row else 0


def get_requirement_by_id(requirement_id: str) -> StoredRequirement | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM requirements WHERE requirement_id = ?",
            (requirement_id,),
        ).fetchone()
    return _row_to_stored(row) if row else None


def get_requirements_by_citation(citation: str) -> list[StoredRequirement]:
    citation = citation.strip()
    match = re.match(r"^(.+?)\s+(\d+(?:\.\d+)+)$", citation)
    if match:
        standard, section = match.group(1).strip(), match.group(2).strip()
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT * FROM requirements
                WHERE source_standard LIKE ?
                  AND (subsection = ? OR section = ? OR subsection LIKE ? OR section LIKE ?)
                ORDER BY page
                LIMIT 20
                """,
                (f"%{standard}%", section, section, f"{section}%", f"{section}%"),
            ).fetchall()
        return [_row_to_stored(r) for r in rows]

    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM requirements
            WHERE source_standard LIKE ?
            ORDER BY page
            LIMIT 10
            """,
            (f"%{citation}%",),
        ).fetchall()
    return [_row_to_stored(r) for r in rows]


def get_requirements_by_ids(requirement_ids: list[str]) -> list[StoredRequirement]:
    if not requirement_ids:
        return []
    placeholders = ",".join("?" for _ in requirement_ids)
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM requirements WHERE requirement_id IN ({placeholders})",
            requirement_ids,
        ).fetchall()
    return [_row_to_stored(r) for r in rows]


def get_requirements_by_standard(standard_name: str, limit: int = 200) -> list[StoredRequirement]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM requirements
            WHERE source_standard LIKE ?
            ORDER BY section, page
            LIMIT ?
            """,
            (f"%{standard_name}%", limit),
        ).fetchall()
    return [_row_to_stored(r) for r in rows]


def search_requirements_keyword(query: str, limit: int = 100) -> list[StoredRequirement]:
    terms = [t for t in re.split(r"\W+", query.lower()) if len(t) > 2]
    if not terms:
        return []
    clauses = " OR ".join(["LOWER(requirement_text) LIKE ?" for _ in terms])
    params = [f"%{t}%" for t in terms]
    params.append(limit)
    with get_conn() as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM requirements
            WHERE {clauses}
            ORDER BY source_standard, section, page
            LIMIT ?
            """,
            params,
        ).fetchall()
    return [_row_to_stored(r) for r in rows]


def _row_to_stored(row) -> StoredRequirement:
    refs = json.loads(row["referenced_standards"] or "[]")
    return StoredRequirement(
        req_code=row["req_code"],
        requirement_id=row["requirement_id"],
        requirement_text=row["requirement_text"],
        source_standard=row["source_standard"],
        section=row["section"] or "",
        subsection=row["subsection"] or "",
        requirement_type=row["requirement_type"] or "",
        referenced_standards=refs,
        applicability=row["applicability"] or "",
        category=row["category"] or "General",
        source_file=row["source_file"] or "",
        page=int(row["page"] or 0),
    )


def get_requirements_collection():
    chroma = chromadb.PersistentClient(path=str(settings.chroma_dir))
    return chroma.get_or_create_collection(
        name=settings.requirements_collection,
        metadata={"hnsw:space": "cosine"},
    )


def index_requirements_in_chroma(records: list[RequirementRecord], client: OpenAI) -> None:
    chroma = chromadb.PersistentClient(path=str(settings.chroma_dir))
    try:
        chroma.delete_collection(settings.requirements_collection)
    except Exception:
        pass
    collection = chroma.create_collection(
        name=settings.requirements_collection,
        metadata={"hnsw:space": "cosine"},
    )
    if not records:
        return

    batch_size = 64
    for i in range(0, len(records), batch_size):
        batch = records[i : i + batch_size]
        embeddings = embed_texts(client, [r.requirement_text for r in batch])
        collection.add(
            ids=[r.requirement_id for r in batch],
            embeddings=embeddings,
            documents=[r.requirement_text for r in batch],
            metadatas=[
                {
                    "source_standard": r.source_standard,
                    "category": r.category,
                    "section": r.section,
                    "source_file": r.source_file,
                    "page": r.page,
                }
                for r in batch
            ],
        )


def semantic_search_requirements(
    query: str,
    client: OpenAI,
    top_k: int | None = None,
) -> list[str]:
    top_k = top_k or settings.top_k_requirements
    collection = get_requirements_collection()
    if collection.count() == 0:
        return []

    embedding = embed_texts(client, [query])[0]
    results = collection.query(
        query_embeddings=[embedding],
        n_results=min(top_k, collection.count()),
        include=["distances"],
    )
    return results.get("ids", [[]])[0]


def corpus_standards() -> list[str]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT source_standard FROM requirements ORDER BY source_standard"
        ).fetchall()
    return [r["source_standard"] for r in rows]


def resolve_standard_in_corpus(reference: str, available: list[str]) -> str | None:
    ref_upper = reference.upper().replace("STANDARD", "").strip()
    ref_digits = re.sub(r"[^\dA-Z.]", "", ref_upper)
    for std in available:
        std_norm = re.sub(r"[^\dA-Z.]", "", std.upper())
        if ref_digits in std_norm or std_norm in ref_digits:
            return std
        if ref_upper.replace(" ", "") in std.upper().replace(" ", ""):
            return std
    return None
