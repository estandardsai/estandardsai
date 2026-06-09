from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: str = ""
    standards_dir: Path = ROOT_DIR / "standards"
    chroma_dir: Path = ROOT_DIR / "data" / "chroma"
    database_path: Path = ROOT_DIR / "data" / "estandards.db"
    admin_reindex_key: str = "change-me"
    monthly_message_limit: int = 10
    default_invite_code: str = "estandards-beta"
    top_k_chunks: int = 8
    embedding_model: str = "text-embedding-3-small"
    llm_model: str = "gpt-4o-mini"
    chunk_size_tokens: int = 600
    chunk_overlap_tokens: int = 100
    chroma_collection: str = "standards"
    requirements_collection: str = "requirements"
    top_k_requirements: int = 100
    max_reference_depth: int = 2
    cors_origins: str = "*"


settings = Settings()

for _path_attr in ("standards_dir", "chroma_dir", "database_path"):
    _path = getattr(settings, _path_attr)
    if not _path.is_absolute():
        setattr(settings, _path_attr, (ROOT_DIR / _path).resolve())
