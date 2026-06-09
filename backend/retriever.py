import chromadb

from config import settings
from ingest import collect_pdf_files
from requirements_store import get_requirement_count


def get_collection():
    chroma = chromadb.PersistentClient(path=str(settings.chroma_dir))
    return chroma.get_or_create_collection(
        name=settings.chroma_collection,
        metadata={"hnsw:space": "cosine"},
    )


def get_index_stats() -> tuple[int, int, int]:
    pdf_count = len(collect_pdf_files())
    chunk_count = 0
    try:
        chunk_count = get_collection().count()
    except Exception:
        chunk_count = 0
    requirement_count = get_requirement_count()
    return pdf_count, chunk_count, requirement_count
