from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI

from config import ROOT_DIR, settings
from db import (
    check_and_increment_usage,
    get_messages_remaining,
    get_session_history,
    get_session_user,
    init_db,
    login_or_register,
    save_query,
)
from ingest import build_index
from models import (
    HealthResponse,
    LoginRequest,
    LoginResponse,
    QueryRequest,
    QueryResponse,
    ReindexResponse,
    RequirementSourceResponse,
    SourceLookupResponse,
)
from requirement_engine import answer_query
from requirements_store import init_requirements_table
from retriever import get_index_stats
from sections_store import init_sections_table
from source_viewer import get_source_by_requirement_id, lookup_citation
from citation_resolver import validate_citation
from models import SourceCitation

APP_DIR = ROOT_DIR / "app"

app = FastAPI(title="eStandards API", version="2.0.0")

_cors_raw = settings.cors_origins.strip()
_cors_origins = ["*"] if _cors_raw in ("", "*") else [o.strip() for o in _cors_raw.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    init_requirements_table()
    init_sections_table()
    settings.standards_dir.mkdir(parents=True, exist_ok=True)
    settings.chroma_dir.mkdir(parents=True, exist_ok=True)


def _require_openai_key() -> None:
    if not settings.openai_api_key or settings.openai_api_key.startswith("sk-your"):
        raise HTTPException(
            status_code=503,
            detail="OPENAI_API_KEY is not configured. Copy .env.example to .env and add your key.",
        )


def _resolve_session(session_id: str | None, x_session_id: str | None) -> str:
    sid = session_id or x_session_id
    if not sid:
        raise HTTPException(status_code=401, detail="Session required. Log in first.")
    user_id = get_session_user(sid)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")
    return sid


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    pdf_count, chunk_count, requirement_count = get_index_stats()
    ready = requirement_count > 0 and bool(settings.openai_api_key)
    return HealthResponse(
        status="ok" if ready else "degraded",
        pdf_count=pdf_count,
        chunk_count=chunk_count,
        requirement_count=requirement_count,
        index_ready=requirement_count > 0,
    )


@app.post("/api/auth/login", response_model=LoginResponse)
def auth_login(body: LoginRequest) -> LoginResponse:
    try:
        session_id, _user_id, remaining = login_or_register(body.email, body.invite_code)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return LoginResponse(
        session_id=session_id,
        email=body.email.strip().lower(),
        messages_remaining=remaining,
    )


@app.get("/api/auth/status")
def auth_status(x_session_id: str | None = Header(default=None)) -> dict:
    if not x_session_id:
        return {"authenticated": False}
    user_id = get_session_user(x_session_id)
    if user_id is None:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "messages_remaining": get_messages_remaining(user_id),
    }


@app.get("/api/history")
def history(x_session_id: str | None = Header(default=None)) -> dict:
    sid = _resolve_session(None, x_session_id)
    return {"history": get_session_history(sid)}


@app.post("/api/query", response_model=QueryResponse)
def query(
    body: QueryRequest,
    x_session_id: str | None = Header(default=None),
) -> QueryResponse:
    _require_openai_key()
    sid = _resolve_session(body.session_id, x_session_id)
    user_id = get_session_user(sid)
    assert user_id is not None

    pdf_count, _chunk_count, requirement_count = get_index_stats()
    if requirement_count == 0:
        raise HTTPException(
            status_code=503,
            detail=(
                f"No indexed requirements ({pdf_count} PDF(s) in standards/). "
                "Run POST /api/admin/reindex after adding PDFs."
            ),
        )

    try:
        check_and_increment_usage(user_id)
    except PermissionError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    client = OpenAI(api_key=settings.openai_api_key)
    response = answer_query(body.question.strip(), output_mode=body.output_mode, client=client)
    save_query(sid, body.question.strip())
    return response


@app.get("/api/source/requirement/{requirement_id}", response_model=RequirementSourceResponse)
def source_by_requirement(
    requirement_id: str,
    x_session_id: str | None = Header(default=None),
) -> RequirementSourceResponse:
    _resolve_session(None, x_session_id)
    result = get_source_by_requirement_id(requirement_id)
    if not result:
        return RequirementSourceResponse(
            requirement_id=requirement_id,
            citation="",
            requirement_text="",
            source_standard="",
            available=False,
            match_type="not_found",
        )
    return result


@app.get("/api/source/citation", response_model=SourceLookupResponse)
def source_by_citation(
    citation: str,
    x_session_id: str | None = Header(default=None),
) -> SourceLookupResponse:
    _resolve_session(None, x_session_id)
    citation = citation.strip()
    if not citation:
        raise HTTPException(status_code=400, detail="Citation is required.")
    result = lookup_citation(citation)
    return result


@app.get("/api/source/validate", response_model=SourceCitation)
def validate_source_citation(
    citation: str,
    x_session_id: str | None = Header(default=None),
) -> SourceCitation:
    _resolve_session(None, x_session_id)
    citation = citation.strip()
    if not citation:
        raise HTTPException(status_code=400, detail="Citation is required.")
    match = validate_citation(citation)
    return SourceCitation(
        label=citation,
        requirement_id=match.requirement_id,
        valid=match.valid,
        matched_section=match.matched_section,
        page=match.page,
        match_type=match.match_type,
    )


@app.post("/api/admin/reindex", response_model=ReindexResponse)
def admin_reindex(x_admin_key: str | None = Header(default=None)) -> ReindexResponse:
    if x_admin_key != settings.admin_reindex_key:
        raise HTTPException(status_code=403, detail="Invalid admin key.")
    _require_openai_key()
    client = OpenAI(api_key=settings.openai_api_key)
    result = build_index(client=client)
    return ReindexResponse(
        pdf_count=result["pdf_count"],
        chunk_count=result["chunk_count"],
        requirement_count=result["requirement_count"],
        section_count=result.get("section_count", 0),
        message=result["message"],
    )


@app.get("/")
def homepage() -> FileResponse:
    index = ROOT_DIR / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="Homepage not found.")
    return FileResponse(index)


if APP_DIR.exists():
    app.mount("/app", StaticFiles(directory=str(APP_DIR), html=True), name="app")
    app.mount("/css", StaticFiles(directory=str(ROOT_DIR / "css")), name="css")
    app.mount("/js", StaticFiles(directory=str(ROOT_DIR / "js")), name="js")
