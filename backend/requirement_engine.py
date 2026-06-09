from openai import OpenAI

from config import settings
from engineering_categories import category_sort_key
from guide_synthesizer import (
    build_compliance_items,
    build_traceability_items,
    enrich_topic_citations,
    synthesize_guide,
)
from models import OutputMode, QueryResponse, ReferencedStandardGap
from requirements_store import (
    StoredRequirement,
    corpus_standards,
    get_requirements_by_ids,
    get_requirements_by_standard,
    resolve_standard_in_corpus,
    search_requirements_keyword,
    semantic_search_requirements,
)


def _merge_requirements(existing: dict[str, StoredRequirement], items: list[StoredRequirement]) -> None:
    for item in items:
        existing[item.requirement_id] = item


def _follow_references(
    seed: dict[str, StoredRequirement],
    query: str,
    available: list[str],
    missing_refs: set[str],
    depth: int = 0,
) -> None:
    if depth >= settings.max_reference_depth:
        return

    references: set[str] = set()
    for req in seed.values():
        for ref in req.referenced_standards:
            references.add(ref)

    for ref in references:
        resolved = resolve_standard_in_corpus(ref, available)
        if not resolved:
            missing_refs.add(ref)
            continue
        if any(r.source_standard == resolved for r in seed.values()):
            continue
        related = get_requirements_by_standard(resolved, limit=settings.top_k_requirements)
        query_terms = [t.lower() for t in query.split() if len(t) > 3]
        filtered = [
            r
            for r in related
            if not query_terms
            or any(t in r.requirement_text.lower() or t in r.category.lower() for t in query_terms)
        ]
        if not filtered:
            filtered = related[: min(20, len(related))]
        before = set(seed.keys())
        _merge_requirements(seed, filtered)
        if set(seed.keys()) - before:
            _follow_references(seed, query, available, missing_refs, depth + 1)


def retrieve_requirements(question: str, client: OpenAI) -> tuple[list[StoredRequirement], set[str], list[str]]:
    req_ids = semantic_search_requirements(question, client)
    keyword_hits = search_requirements_keyword(question, limit=settings.top_k_requirements)

    merged: dict[str, StoredRequirement] = {}
    _merge_requirements(merged, get_requirements_by_ids(req_ids))
    _merge_requirements(merged, keyword_hits)

    if not merged:
        return [], set(), []

    available = corpus_standards()
    missing_refs: set[str] = set()
    _follow_references(merged, question, available, missing_refs)

    all_reqs = list(merged.values())
    all_reqs.sort(key=lambda r: (category_sort_key(r.category), r.source_standard, r.section, r.page))
    return all_reqs, missing_refs, available


def _incompleteness_reasons(
    req_count: int,
    missing_refs: set[str],
    available: list[str],
) -> list[str]:
    reasons: list[str] = []
    if req_count >= settings.top_k_requirements:
        reasons.append(
            f"Analysis based on up to {settings.top_k_requirements} source requirements; additional matches may exist."
        )
    if missing_refs:
        reasons.append(
            "Some referenced standards are not in the indexed corpus; cross-standard guidance may be incomplete."
        )
    if len(available) == 1:
        reasons.append("Only one standard is indexed; requirements from other referenced standards may be missing.")
    return reasons


def answer_query(
    question: str,
    output_mode: OutputMode = "design_engineer",
    client: OpenAI | None = None,
) -> QueryResponse:
    client = client or OpenAI(api_key=settings.openai_api_key)
    question = question.strip()

    all_reqs, missing_refs, available = retrieve_requirements(question, client)

    if not all_reqs:
        return QueryResponse(
            question=question,
            output_mode=output_mode,
            may_be_incomplete=True,
            incompleteness_reasons=[
                "No matching requirements found in indexed corpus.",
                "Reindex after adding PDFs or broaden your query.",
            ],
        )

    by_id = {r.requirement_id: r for r in all_reqs}
    reasons = _incompleteness_reasons(len(all_reqs), missing_refs, available)

    executive_summary, design_inputs, topics, deliverables, referenced = synthesize_guide(
        question, all_reqs, client=client
    )

    enrich_topic_citations(topics)
    topics.sort(key=lambda t: category_sort_key(t.topic))

    compliance_items = build_compliance_items(topics, by_id)
    traceability_items = build_traceability_items(all_reqs)

    if not referenced:
        ref_set: set[str] = set()
        for req in all_reqs:
            ref_set.update(req.referenced_standards)
        referenced = sorted(ref_set)

    return QueryResponse(
        question=question,
        output_mode=output_mode,
        executive_summary=executive_summary,
        design_inputs=design_inputs,
        topics=topics,
        deliverables=deliverables,
        referenced_standards=referenced,
        compliance_items=compliance_items,
        traceability_items=traceability_items,
        requirements_analyzed=len(all_reqs),
        may_be_incomplete=bool(reasons or missing_refs),
        incompleteness_reasons=reasons,
        missing_referenced_standards=[
            ReferencedStandardGap(reference=ref, status="not_in_corpus")
            for ref in sorted(missing_refs)
        ],
    )
