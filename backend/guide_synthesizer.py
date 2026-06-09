import json

from openai import OpenAI

from config import settings
from engineering_categories import ENGINEERING_CATEGORIES
from models import (
    ComplianceItem,
    DeliverableItem,
    EngineeringRequirement,
    TopicHierarchy,
    TraceabilityItem,
)
from requirements_store import StoredRequirement
from text_normalize import normalize_to_list, normalize_to_string
from citation_resolver import citations_for_requirement_ids
from source_viewer import match_to_citation_model
from models import SourceCitation

SYSTEM_PROMPT = """You are eStandards, an engineering standards assistant for design engineers.

This is NOT a legal compliance database. Produce actionable engineering design guidance.

CRITICAL RULES:
1. Use ONLY the SOURCE REQUIREMENTS provided. Never invent requirements.
2. Convert legal language (SHALL, MUST, REQUIRED) into clear engineer-friendly statements.
   BAD: "ESS shall be listed in accordance with UL 9540"
   GOOD: "ESS must be listed to UL 9540"
3. AGGREGATE related requirements into concise bullet points. Do NOT output one bullet per SHALL statement when they address the same design action.
4. Every aggregated requirement MUST include valid requirement_ids from the sources.
   Do NOT invent section numbers. Section citations are derived from requirement_ids server-side.
5. Omit topics with no supporting source requirements.
6. Return valid JSON matching the schema exactly.

Engineering topic categories (use these exact names when applicable):
Applicability, Design Inputs, Equipment Requirements, Layout Requirements,
Electrical Requirements, Fire Protection Requirements, Ventilation Requirements,
Monitoring & Controls, Documentation & Submittals, Commissioning,
Operations & Maintenance, AHJ Approval Requirements, Referenced Standards

For each topic include:
- summary: 1-2 sentence overview for the engineer
- engineer_notes: practical design guidance (optional, brief)
- requirements: aggregated actionable bullets with requirement_ids and source_citations
- design_considerations: key factors to evaluate during design (optional)
- source_references: deduplicated list of section citations

Also produce:
- executive_summary: 2-4 sentences answering the user's question
- design_inputs: information the engineer must determine (e.g. battery chemistry, indoor/outdoor)
- deliverables: drawings, plans, calculations, and submittals required (site plan, one-line, etc.)
- referenced_standards: UL/NFPA/ANSI/IEEE standards referenced in the answer"""


def _source_citation(req: StoredRequirement) -> str:
    section_ref = req.subsection or req.section
    if section_ref:
        return f"{req.source_standard} {section_ref}"
    return req.source_standard


def _format_requirements(requirements: list[StoredRequirement]) -> str:
    blocks = []
    for req in requirements[:80]:
        blocks.append(
            f"[requirement_id={req.requirement_id}] "
            f"category={req.category} "
            f"source={_source_citation(req)}\n"
            f"{req.requirement_text}"
        )
    if len(requirements) > 80:
        blocks.append(f"... and {len(requirements) - 80} more requirements omitted from prompt")
    return "\n\n---\n\n".join(blocks)


def _valid_ids(requirements: list[StoredRequirement]) -> set[str]:
    return {r.requirement_id for r in requirements}


def _filter_engineering_req(
    item: dict,
    valid: set[str],
    by_id: dict[str, StoredRequirement],
) -> EngineeringRequirement | None:
    req_ids = [rid for rid in item.get("requirement_ids", []) if rid in valid]
    if not req_ids:
        return None

    matches = citations_for_requirement_ids(req_ids, by_id)
    citations = [match_to_citation_model(m) for m in matches if m.valid]
    citation_labels = [c.label for c in citations]

    text = (item.get("text") or "").strip()
    if not text:
        return None

    return EngineeringRequirement(
        text=text,
        source_citations=citation_labels,
        requirement_ids=req_ids,
        citations=citations,
    )


def synthesize_guide(
    question: str,
    requirements: list[StoredRequirement],
    client: OpenAI | None = None,
) -> tuple[str, list[str], list[TopicHierarchy], list[DeliverableItem], list[str]]:
    if not requirements:
        return "", [], [], [], []

    client = client or OpenAI(api_key=settings.openai_api_key)
    valid = _valid_ids(requirements)
    by_id = {r.requirement_id: r for r in requirements}

    user_content = (
        f"USER QUESTION:\n{question}\n\n"
        f"SOURCE REQUIREMENTS ({len(requirements)} total, showing up to 80):\n"
        f"{_format_requirements(requirements)}\n\n"
        "Return JSON with keys: executive_summary, design_inputs, topics, deliverables, referenced_standards.\n"
        "topics: array of objects with topic, summary, engineer_notes, requirements "
        "(array of {text, requirement_ids, source_citations}), design_considerations, source_references.\n"
        "deliverables: array of {name, description, source_citations}.\n"
        f"Prefer these topic names when applicable: {', '.join(ENGINEERING_CATEGORIES)}"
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

    executive_summary = normalize_to_string(parsed.get("executive_summary"))
    design_inputs = normalize_to_list(parsed.get("design_inputs"))

    topics: list[TopicHierarchy] = []
    for topic_data in parsed.get("topics", []):
        eng_reqs: list[EngineeringRequirement] = []
        for item in topic_data.get("requirements", []):
            filtered = _filter_engineering_req(item, valid, by_id)
            if filtered:
                eng_reqs.append(filtered)
        if not eng_reqs and not (topic_data.get("summary") or "").strip():
            continue
        topics.append(
            TopicHierarchy(
                topic=(topic_data.get("topic") or "General").strip(),
                summary=normalize_to_string(topic_data.get("summary")),
                engineer_notes=normalize_to_string(topic_data.get("engineer_notes")),
                requirements=eng_reqs,
                design_considerations=normalize_to_list(topic_data.get("design_considerations")),
                source_references=normalize_to_list(topic_data.get("source_references")),
            )
        )

    deliverables: list[DeliverableItem] = []
    for item in parsed.get("deliverables", []):
        name = (item.get("name") or "").strip()
        if not name:
            continue
        deliverables.append(
            DeliverableItem(
                name=name,
                description=(item.get("description") or "").strip(),
                source_citations=normalize_to_list(item.get("source_citations")),
            )
        )

    referenced = normalize_to_list(parsed.get("referenced_standards"))

    return executive_summary, design_inputs, topics, deliverables, referenced


def build_compliance_items(
    topics: list[TopicHierarchy],
    by_id: dict[str, StoredRequirement],
) -> list[ComplianceItem]:
    items: list[ComplianceItem] = []
    seen: set[str] = set()
    for topic in topics:
        for eng_req in topic.requirements:
            for rid in eng_req.requirement_ids:
                if rid in seen or rid not in by_id:
                    continue
                seen.add(rid)
                stored = by_id[rid]
                section = stored.subsection or stored.section or "—"
                items.append(
                    ComplianceItem(
                        requirement=eng_req.text,
                        source=stored.source_standard,
                        section=section,
                        requirement_id=rid,
                    )
                )
    return items


def enrich_topic_citations(topics: list[TopicHierarchy]) -> None:
    for topic in topics:
        seen: set[str] = set()
        citations: list[SourceCitation] = []
        labels: list[str] = []
        for eng_req in topic.requirements:
            for cit in eng_req.citations:
                if cit.requirement_id in seen:
                    continue
                seen.add(cit.requirement_id)
                citations.append(cit)
                labels.append(cit.label)
        topic.source_citations = citations
        topic.source_references = labels


def build_traceability_items(
    requirements: list[StoredRequirement],
) -> list[TraceabilityItem]:
    items: list[TraceabilityItem] = []
    for req in requirements:
        section = req.subsection or req.section or "—"
        items.append(
            TraceabilityItem(
                requirement_text=req.requirement_text,
                source=req.source_standard,
                section=section,
                requirement_type=req.requirement_type,
                topic=req.category,
                requirement_id=req.requirement_id,
            )
        )
    return items
