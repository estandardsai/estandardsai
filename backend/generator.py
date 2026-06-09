import json

from openai import OpenAI

from config import settings
from models import LLMPanelOutput, PanelItem, QueryResponse, SourceExcerpt
from retriever import RetrievedChunk

SYSTEM_PROMPT = """You are eStandards, a citation-only engineering standards assistant.

CRITICAL RULES:
1. Use ONLY the SOURCE CHUNKS provided below. Never use outside knowledge.
2. Every panel item MUST reference one or more valid chunk_id values from the sources.
3. If the sources do not contain information for a topic, add it to not_found — do NOT invent requirements.
4. Do not paraphrase beyond minimal clarity; stay faithful to source wording.
5. Include standard name and section_ref when visible in the chunk.
6. Return valid JSON matching the schema exactly.

Panel guidance:
- applicable_standards: which UL/NFPA/ANSI/IEEE documents apply and their scope
- design_requirements: mandatory design criteria (electrical, fire, mechanical, layout)
- materials_listings: equipment, UL listings, rated components, materials
- tests_qualifications: required tests (fire, vibration, thermal, commissioning, etc.)
- installation_life_safety: clearances, egress, suppression, shutdown, spatial requirements
- related_standards: cross-references and additional standards to review
- not_found: list of topics the user asked about that are NOT in the sources"""


def _format_sources(chunks: list[RetrievedChunk]) -> str:
    blocks = []
    for chunk in chunks:
        blocks.append(
            f"[chunk_id={chunk.chunk_id}] source={chunk.source} page={chunk.page}\n"
            f"section={chunk.section}\n"
            f"{chunk.text}"
        )
    return "\n\n---\n\n".join(blocks)


def _valid_chunk_ids(chunks: list[RetrievedChunk]) -> set[str]:
    return {c.chunk_id for c in chunks}


def _filter_items(items: list[PanelItem], valid_ids: set[str]) -> list[PanelItem]:
    filtered: list[PanelItem] = []
    for item in items:
        valid_refs = [cid for cid in item.chunk_ids if cid in valid_ids]
        if valid_refs:
            filtered.append(
                PanelItem(
                    text=item.text,
                    chunk_ids=valid_refs,
                    standard=item.standard,
                    section_ref=item.section_ref,
                    category=item.category,
                )
            )
    return filtered


def generate_response(
    question: str,
    chunks: list[RetrievedChunk],
    client: OpenAI | None = None,
) -> QueryResponse:
    valid_ids = _valid_chunk_ids(chunks)

    if not chunks:
        return QueryResponse(
            question=question,
            not_found=[
                "No indexed content available. Add PDFs to the standards/ folder and run reindex.",
            ],
            chunks_used=0,
        )

    client = client or OpenAI(api_key=settings.openai_api_key)
    user_content = (
        f"USER QUESTION:\n{question}\n\n"
        f"SOURCE CHUNKS:\n{_format_sources(chunks)}\n\n"
        "Return JSON with keys: applicable_standards, design_requirements, "
        "materials_listings, tests_qualifications, installation_life_safety, "
        "related_standards, not_found. Each panel key (except not_found) is an array "
        "of objects with: text, chunk_ids (array of strings), standard, section_ref, category."
    )

    completion = client.chat.completions.create(
        model=settings.llm_model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        temperature=0,
    )

    raw = completion.choices[0].message.content or "{}"
    parsed = json.loads(raw)
    llm_output = LLMPanelOutput.model_validate(parsed)

    source_excerpts = [
        SourceExcerpt(
            chunk_id=c.chunk_id,
            source=c.source,
            page=c.page,
            text=c.text,
            section=c.section,
        )
        for c in chunks
    ]

    return QueryResponse(
        question=question,
        applicable_standards=_filter_items(llm_output.applicable_standards, valid_ids),
        design_requirements=_filter_items(llm_output.design_requirements, valid_ids),
        materials_listings=_filter_items(llm_output.materials_listings, valid_ids),
        tests_qualifications=_filter_items(llm_output.tests_qualifications, valid_ids),
        installation_life_safety=_filter_items(llm_output.installation_life_safety, valid_ids),
        related_standards=_filter_items(llm_output.related_standards, valid_ids),
        not_found=llm_output.not_found,
        source_excerpts=source_excerpts,
        chunks_used=len(chunks),
    )
