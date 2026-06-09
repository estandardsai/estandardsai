from db import get_conn
from section_extractor import SectionRecord


def init_sections_table() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sections (
                section_id TEXT PRIMARY KEY,
                standard TEXT NOT NULL,
                chapter TEXT,
                section TEXT,
                subsection TEXT,
                page INTEGER,
                text TEXT,
                source_file TEXT,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_sections_standard_sub
                ON sections(standard, subsection);
            CREATE INDEX IF NOT EXISTS idx_sections_standard_sec
                ON sections(standard, section);
            CREATE INDEX IF NOT EXISTS idx_sections_standard_ch
                ON sections(standard, chapter);
            """
        )


def clear_sections() -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM sections")


def save_sections(records: list[SectionRecord]) -> int:
    from db import _now_iso

    with get_conn() as conn:
        for record in records:
            conn.execute(
                """
                INSERT OR REPLACE INTO sections (
                    section_id, standard, chapter, section, subsection,
                    page, text, source_file, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.section_id,
                    record.standard,
                    record.chapter,
                    record.section,
                    record.subsection,
                    record.page,
                    record.text,
                    record.source_file,
                    _now_iso(),
                ),
            )
    return len(records)


def get_section_count() -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) AS c FROM sections").fetchone()
        return int(row["c"]) if row else 0


def get_section_by_id(section_id: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sections WHERE section_id = ?", (section_id,)).fetchone()
    return dict(row) if row else None
