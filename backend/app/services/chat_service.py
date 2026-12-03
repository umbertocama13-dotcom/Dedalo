"""The 3.0 chat: operator's context -> applicable problems -> semantic retrieval -> ranked causes.

1. The context (line, and optionally component, model, variant) is checked against the registry.
2. Validated problems are filtered with the flag rules (problem_scope.applies_to).
3. The matcher compares the operator's text with the problem descriptions: the problems
   come out ordered by similarity, with an estimated probability.
4. The causes of each problem are ordered by how many times they solved it (cause_ranking).

Problems, causes and solutions always come from the database. When enabled, the LLM can only
ask a question or narrow the retrieved problems; if it fails or answers with something
invalid, the deterministic flow answers instead.

The matchers work on MatchCandidate: a problem travels there with its id in diagnostic_id and
its description in symptom_description; causes and solutions fill the other texts only to
give the LLM something to choose with.
"""

import logging
from collections.abc import Sequence
from typing import Any, Literal

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.config import Settings
from app.repositories import chat_log_repository, problems_repository
from app.repositories import registry_repository as registry
from app.schemas.chat import CauseView, ChatRequest, ChatResponse, ChoiceOption, FollowUp, ProblemHypothesis, SolutionView
from app.services import llm_advisor_service
from app.services.ai.base import AIProvider, AIProviderError
from app.services.cause_ranking import Cause, Solution, rank_causes
from app.services.disambiguation_service import build_choice
from app.services.matching.base import Matcher, MatchCandidate, MatchResult, sort_results
from app.services.probability_service import probabilities_with_unknown
from app.services.problem_scope import OperatorContext, ProblemScope, applies_to

logger = logging.getLogger(__name__)

HIGH_CONFIDENCE_MESSAGE = "Problems found in the knowledge base, ordered by estimated probability."
LOW_CONFIDENCE_MESSAGE = (
    "No problem matches the description with certainty: verify them carefully or describe the problem in more detail."
)
NO_MATCH_MESSAGE = (
    "No problem in the knowledge base matches this description for the selected context. "
    "No procedure is suggested: contact a specialized technician."
)


def chat(connection: Connection, request: ChatRequest, matcher: Matcher, ai_provider: AIProvider, settings: Settings) -> ChatResponse:
    """Answers one turn of the conversation.

    Args:
        connection: Open database connection.
        request: Context, conversation and problems excluded by the operator.
        matcher: Matching engine (deterministic).
        ai_provider: AI backend; with ``enabled`` False the flow is fully deterministic.
        settings: Thresholds, temperature and limits of the conversation.

    Returns:
        The problems with probabilities and ranked causes and an optional follow-up
        question, or "no_match" when nothing in the knowledge base fits.

    Raises:
        HTTPException: 404 if line, component, model or variant do not exist; 400 if one of
            them is inactive or they do not belong together (component of another line,
            variant of another model, model or variant not processed on the line).
    """
    context_label = validate_context(connection, request)
    problems = {problem["id"]: problem for problem in applicable_problems(connection, request)}
    candidates = [to_candidate(problem) for problem in problems.values()]
    operator_texts = [message.content for message in request.messages if message.role == "operator"]
    results = _retrieve(matcher, operator_texts, candidates, settings.max_candidates)
    if not results:
        return ChatResponse(status="no_match", mode="deterministic", message=NO_MATCH_MESSAGE)

    counts = chat_log_repository.resolved_cause_counts(connection, [result.candidate.diagnostic_id for result in results])
    if not ai_provider.enabled:
        return _deterministic_response(results, problems, counts, settings, ai_fallback=False)

    questions_asked = sum(1 for message in request.messages if message.role == "assistant")
    try:
        decision = llm_advisor_service.decide(
            ai_provider,
            results,
            request.messages,
            questions_left=max(settings.max_llm_questions - questions_asked, 0),
            context_label=context_label,
        )
    except AIProviderError as error:
        # A missing, slow or misbehaving model must not block the deterministic answer.
        logger.warning("LLM step unavailable, answering deterministically: %s", error)
        return _deterministic_response(results, problems, counts, settings, ai_fallback=True)
    return _llm_response(decision, results, problems, counts, settings)


def validate_context(connection: Connection, request: ChatRequest) -> str:
    """Checks the operator's selections against the registry.

    Args:
        connection: Open database connection.
        request: The chat request.

    Returns:
        A readable description of the context, for the LLM prompt.

    Raises:
        HTTPException: 404 for an element that does not exist, 400 for an inactive one or
            for elements that do not belong together.
    """
    line = _active(registry.get_line(connection, request.line_id), "Production line")
    parts = [f"linea {line['code']} {line['name']}"]
    if request.component_id is not None:
        component = _active(registry.get_component(connection, request.component_id), "Component")
        if component["line_id"] != line["id"]:
            raise _bad_request("The component does not belong to the selected production line")
        parts.append(f"componente {component['code']} {component['name']}")
    if request.model_id is not None:
        model = _active(registry.get_model(connection, request.model_id), "Model")
        variants_on_line = [
            variant
            for variant in registry.list_variants(connection)
            if variant["model_id"] == model["id"] and variant["is_active"] and line["id"] in variant["line_ids"]
        ]
        if not variants_on_line:
            raise _bad_request("The model is not processed on the selected production line")
        parts.append(f"modello {model['name']}")
        if request.variant_id is not None:
            variant = _active(registry.get_variant(connection, request.variant_id), "Variant")
            if variant["model_id"] != model["id"]:
                raise _bad_request("The variant does not belong to the selected model")
            if line["id"] not in variant["line_ids"]:
                raise _bad_request("The variant is not processed on the selected production line")
            parts.append(f"variante {variant['code']}")
    return ", ".join(parts)


def applicable_problems(connection: Connection, request: ChatRequest) -> list[dict[str, Any]]:
    """Loads the validated problems that apply to the operator's context, minus the excluded ones."""
    component_lines = {component["id"]: component["line_id"] for component in registry.list_components(connection)}
    variant_models = {variant["id"]: variant["model_id"] for variant in registry.list_variants(connection)}
    context = OperatorContext(
        line_id=request.line_id, component_id=request.component_id, model_id=request.model_id, variant_id=request.variant_id
    )
    excluded = set(request.excluded_problem_ids)
    return [
        problem
        for problem in problems_repository.list_problems(connection, validation_status="validated")
        if problem["id"] not in excluded and applies_to(_scope(problem, component_lines, variant_models), context)
    ]


def _scope(problem: dict[str, Any], component_lines: dict[int, int], variant_models: dict[int, int]) -> ProblemScope:
    components_by_line: dict[int, set[int]] = {}
    for component_id in problem["component_ids"]:
        components_by_line.setdefault(component_lines[component_id], set()).add(component_id)
    return ProblemScope(
        line_ids=frozenset(problem["line_ids"]),
        component_ids_by_line={line: frozenset(ids) for line, ids in components_by_line.items()},
        model_ids=frozenset(problem["model_ids"]),
        variant_ids=frozenset(problem["variant_ids"]),
        variant_model_ids=frozenset(variant_models[variant_id] for variant_id in problem["variant_ids"]),
    )


def to_candidate(problem: dict[str, Any]) -> MatchCandidate:
    return MatchCandidate(
        diagnostic_id=problem["id"],
        symptom_description=problem["description"],
        affected_component="",
        probable_cause=" | ".join(cause["description"] for cause in problem["causes"]),
        recommended_solution=" | ".join(s["description"] for cause in problem["causes"] for s in cause["solutions"]),
    )


def _retrieve(matcher: Matcher, texts: Sequence[str], candidates: Sequence[MatchCandidate], limit: int) -> list[MatchResult]:
    """Matches every operator message and keeps the best score of each problem.

    Later messages are often answers ("sì, dopo il cambio formato") that match nothing on
    their own: taking the best score per problem keeps the first description relevant.
    """
    best: dict[int, MatchResult] = {}
    for text in texts:
        for result in matcher.match(text, candidates):
            current = best.get(result.candidate.diagnostic_id)
            if current is None or result.score > current.score:
                best[result.candidate.diagnostic_id] = result
    return sort_results(list(best.values()))[:limit]


def _deterministic_response(
    results: list[MatchResult], problems: dict[int, dict[str, Any]], counts: dict[int, dict[int, int]], settings: Settings, ai_fallback: bool
) -> ChatResponse:
    confidence = _confidence(results, settings)
    hypotheses, unknown_probability = _hypotheses(results, problems, counts, settings)
    choice = build_choice(results, low_confidence=confidence == "low", score_gap=settings.disambiguation_score_gap)
    return ChatResponse(
        status="hypotheses",
        confidence=confidence,
        mode="deterministic",
        ai_fallback=ai_fallback,
        message=HIGH_CONFIDENCE_MESSAGE if confidence == "high" else LOW_CONFIDENCE_MESSAGE,
        hypotheses=hypotheses,
        unknown_probability=unknown_probability,
        follow_up=None
        if choice is None
        else FollowUp(
            type="choice",
            question=choice.question,
            options=[ChoiceOption(label=option.label, problem_ids=option.diagnostic_ids) for option in choice.options],
        ),
    )


def _llm_response(
    decision: llm_advisor_service.Decision,
    results: list[MatchResult],
    problems: dict[int, dict[str, Any]],
    counts: dict[int, dict[int, int]],
    settings: Settings,
) -> ChatResponse:
    """Applies a validated model decision: it decides which problems stay, never their order or probability."""
    if decision.action == "no_match":
        return ChatResponse(status="no_match", mode="llm", message=NO_MATCH_MESSAGE)
    follow_up = None
    kept = results
    if decision.action == "narrow":
        kept = [result for result in results if result.candidate.diagnostic_id in decision.diagnostic_ids]
    else:
        follow_up = FollowUp(type="question", question=decision.question)
    confidence = _confidence(kept, settings)
    hypotheses, unknown_probability = _hypotheses(kept, problems, counts, settings)
    return ChatResponse(
        status="hypotheses",
        confidence=confidence,
        mode="llm",
        message=HIGH_CONFIDENCE_MESSAGE if confidence == "high" else LOW_CONFIDENCE_MESSAGE,
        hypotheses=hypotheses,
        unknown_probability=unknown_probability,
        follow_up=follow_up,
    )


def _confidence(results: list[MatchResult], settings: Settings) -> Literal["high", "low"]:
    return "high" if results[0].score >= settings.semantic_match_threshold else "low"


def _hypotheses(
    results: list[MatchResult], problems: dict[int, dict[str, Any]], counts: dict[int, dict[int, int]], settings: Settings
) -> tuple[list[ProblemHypothesis], int]:
    """Builds the hypotheses with whole percentages (summing to 100 with "none of these") and ranked causes."""
    percentages, unknown_probability = probabilities_with_unknown(
        [result.score for result in results], settings.probability_temperature, settings.probability_unknown_score
    )
    hypotheses = []
    for result, percentage in zip(results, percentages, strict=True):
        problem = problems[result.candidate.diagnostic_id]
        causes = [
            Cause(
                position=cause["position"],
                description=cause["description"],
                solutions=tuple(Solution(position=s["position"], description=s["description"]) for s in cause["solutions"]),
            )
            for cause in problem["causes"]
        ]
        ranked = rank_causes(causes, counts.get(problem["id"], {}))
        hypotheses.append(
            ProblemHypothesis(
                problem_id=problem["id"],
                description=problem["description"],
                score=result.score,
                probability=percentage,
                causes=[
                    CauseView(
                        position=item.cause.position,
                        description=item.cause.description,
                        resolved_count=item.resolved_count,
                        solutions=[SolutionView(position=s.position, description=s.description) for s in item.cause.solutions],
                    )
                    for item in ranked
                ],
            )
        )
    return hypotheses, unknown_probability


def _active(element: dict[str, Any] | None, label: str) -> dict[str, Any]:
    if element is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{label} not found")
    if not element["is_active"]:
        raise _bad_request(f"{label} is deactivated")
    return element


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
