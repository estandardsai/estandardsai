from typing import Literal

from pydantic import BaseModel, Field

OutputMode = Literal["design_engineer", "compliance", "traceability"]


class SourceCitation(BaseModel):
    label: str
    requirement_id: str = ""
    valid: bool = False
    matched_section: str = ""
    page: int = 0
    match_type: str = ""


class EngineeringRequirement(BaseModel):
    text: str
    source_citations: list[str] = Field(default_factory=list)
    requirement_ids: list[str] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)


class TopicHierarchy(BaseModel):
    topic: str
    summary: str = ""
    engineer_notes: str = ""
    requirements: list[EngineeringRequirement] = Field(default_factory=list)
    design_considerations: list[str] = Field(default_factory=list)
    source_references: list[str] = Field(default_factory=list)
    source_citations: list[SourceCitation] = Field(default_factory=list)


class DeliverableItem(BaseModel):
    name: str
    description: str = ""
    source_citations: list[str] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)


class ComplianceItem(BaseModel):
    requirement: str
    source: str
    section: str
    requirement_id: str = ""


class TraceabilityItem(BaseModel):
    requirement_text: str
    source: str
    section: str
    requirement_type: str = ""
    topic: str = ""
    requirement_id: str = ""


class RequirementSourceResponse(BaseModel):
    requirement_id: str
    citation: str
    requirement_text: str
    source_standard: str
    section: str = ""
    subsection: str = ""
    page: int = 0
    source_file: str = ""
    page_text: str = ""
    page_excerpt: str = ""
    requirement_type: str = ""
    matched_section: str = ""
    match_type: str = ""
    available: bool = True


class SourceLookupResponse(BaseModel):
    citation: str
    sources: list[RequirementSourceResponse] = Field(default_factory=list)
    available: bool = False
    matched_section: str = ""
    match_type: str = ""
    message: str = ""


class ReferencedStandardGap(BaseModel):
    reference: str
    status: Literal["not_in_corpus"] = "not_in_corpus"


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=4000)
    session_id: str | None = None
    output_mode: OutputMode = "design_engineer"


class QueryResponse(BaseModel):
    question: str
    output_mode: OutputMode = "design_engineer"
    executive_summary: str = ""
    design_inputs: list[str] = Field(default_factory=list)
    topics: list[TopicHierarchy] = Field(default_factory=list)
    deliverables: list[DeliverableItem] = Field(default_factory=list)
    referenced_standards: list[str] = Field(default_factory=list)
    compliance_items: list[ComplianceItem] = Field(default_factory=list)
    traceability_items: list[TraceabilityItem] = Field(default_factory=list)
    requirements_analyzed: int = 0
    may_be_incomplete: bool = False
    incompleteness_reasons: list[str] = Field(default_factory=list)
    missing_referenced_standards: list[ReferencedStandardGap] = Field(default_factory=list)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=320)
    invite_code: str = Field(..., min_length=1, max_length=128)


class LoginResponse(BaseModel):
    session_id: str
    email: str
    messages_remaining: int


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    pdf_count: int
    chunk_count: int
    requirement_count: int
    index_ready: bool


class ReindexResponse(BaseModel):
    pdf_count: int
    chunk_count: int
    requirement_count: int
    section_count: int = 0
    message: str
