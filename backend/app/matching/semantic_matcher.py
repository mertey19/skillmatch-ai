"""Section-level semantic comparison between a CV and a job posting.

``docs/scoring.md`` §2.3 deliberately rules out a single "whole CV against the
whole posting" cosine: both documents are dominated by boilerplate, so that one
number saturates and stops separating a good candidate from a bad one. Four
narrow comparisons are made instead, and their weighted mean — renormalised
over the comparisons that actually have data on *both* sides — becomes the
semantic sub-score.

This module also owns the "text views" of a CV and a posting (which fragments
represent the experience, the projects, the responsibilities, …) so that every
matcher describes the same document in the same way; :mod:`app.matching.
project_matcher` reuses them.

Privacy: everything read here comes from :class:`~app.schemas.cv.ParsedCV` /
:class:`~app.schemas.job.ParsedJobDescription`, whose contents the CV parser has
already run through the PII filter. Excerpts reported in ``top_pairs`` are
therefore redacted text, and they are additionally capped to a short quote.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.domain.enums import (
    CVSectionType,
    EmbeddingBackendKind,
    EvidenceKind,
    RequirementLevel,
)
from app.nlp.embedding_service import EmbeddingService
from app.nlp.text_preprocessor import (
    extract_bullets,
    fold,
    join_non_empty,
    truncate_for_embedding,
)
from app.schemas.cv import ParsedCV, ProjectEntry
from app.schemas.job import ParsedJobDescription
from app.schemas.matching import SemanticMatchResult, SemanticPair

logger = get_logger(__name__)

# ------------------------------------------------------------------ weights
#: Weight of "CV summary vs the role description" (docs/scoring.md §2.3).
SUMMARY_WEIGHT = 0.25
#: Weight of "experience bullets vs responsibilities".
EXPERIENCE_WEIGHT = 0.35
#: Weight of "project descriptions vs responsibilities".
PROJECT_WEIGHT = 0.25
#: Weight of "skills context vs the technical body of the posting".
SKILLS_CONTEXT_WEIGHT = 0.15

# ---------------------------------------------------------------- behaviour
#: Fragments shorter than this are punctuation noise rather than a statement.
MIN_FRAGMENT_CHARS = 8
#: Upper bound of encoded fragments per side. Keeps one pathological document
#: from turning a single analysis into thousands of encode calls.
MAX_FRAGMENTS = 40
#: Length of the quotes reported in ``top_pairs``.
EXCERPT_CHARS = 180
#: How many individual pairs the explanation layer receives.
TOP_PAIR_LIMIT = 5
#: Component confidence indexed by the number of comparisons that had data on
#: both sides; fewer comparisons means the aggregate rests on less evidence.
CONFIDENCE_BY_COMPARISONS: tuple[float, ...] = (0.0, 0.40, 0.65, 0.90, 0.90)
#: docs/scoring.md §2.3 — the lexical fallback backend may not claim more.
LEXICAL_CONFIDENCE_CAP = 0.45


def clamp_similarity(value: float) -> float:
    """Keep a cosine inside the schema's ``[-1, 1]`` bound despite float drift."""
    return round(min(1.0, max(-1.0, value)), 4)


def _excerpt(text: str) -> str:
    """Return a short single-line quote suitable for the API payload."""
    collapsed = " ".join(text.split())
    if len(collapsed) <= EXCERPT_CHARS:
        return collapsed
    return truncate_for_embedding(collapsed, EXCERPT_CHARS).rstrip() + "..."


def _unique_fragments(texts: Iterable[str], *, limit: int = MAX_FRAGMENTS) -> list[str]:
    """Collapse whitespace, drop noise and duplicates, cap the fragment count.

    Deduplication is case- and accent-insensitive because CV bullets are often
    repeated verbatim between an "experience" and a "projects" block.
    """
    seen: set[str] = set()
    result: list[str] = []
    for text in texts:
        collapsed = " ".join(text.split())
        if len(collapsed) < MIN_FRAGMENT_CHARS:
            continue
        key = fold(collapsed)
        if key in seen:
            continue
        seen.add(key)
        result.append(collapsed)
        if len(result) >= limit:
            break
    return result


# --------------------------------------------------------------- text views
def build_responsibility_texts(job: ParsedJobDescription) -> list[str]:
    """Return the "what you will actually do" fragments of a posting.

    When the posting has no responsibilities heading the bullets of its
    unspecified blocks are used instead. Requirement blocks stay out on
    purpose: the skill comparisons already cover them, and folding them in
    here would count the same evidence twice.
    """
    if job.responsibilities:
        return _unique_fragments(job.responsibilities)
    fallback: list[str] = []
    for section in job.sections:
        if section.requirement_level is RequirementLevel.UNSPECIFIED:
            fallback.extend(extract_bullets(section.content))
    return _unique_fragments(fallback)


def build_job_role_text(
    job: ParsedJobDescription, responsibilities: list[str], *, max_chars: int
) -> str:
    """Compose the role description a CV summary is compared against."""
    return truncate_for_embedding(join_non_empty([job.title, *responsibilities], "\n"), max_chars)


def build_job_technical_body(
    job: ParsedJobDescription, responsibilities: list[str], *, max_chars: int
) -> str:
    """Compose the posting's technical body: demanded skills plus the role.

    Surface forms are used rather than canonical names so the text stays close
    to how the posting is actually written.
    """
    seen: set[str] = set()
    surfaces: list[str] = []
    for requirement in job.all_skills:
        term = (requirement.surface_form or requirement.canonical_name).strip()
        if not term:
            continue
        key = fold(term)
        if key in seen:
            continue
        seen.add(key)
        surfaces.append(term)
    parts = [", ".join(surfaces), *responsibilities]
    return truncate_for_embedding(join_non_empty(parts, "\n"), max_chars)


def build_skills_context_text(cv: ParsedCV, *, max_chars: int) -> str:
    """Compose the CV's skill context: the skills block plus each evidence line.

    A bare list of skill names embeds poorly — the sentence that evidenced a
    skill is what carries the domain signal, so both go in. Strongest skills
    come first because the text is truncated before encoding.
    """
    parts: list[str] = []
    section = cv.section(CVSectionType.SKILLS)
    if section is not None and section.content.strip():
        parts.append(section.content.strip())
    ordered = sorted(cv.skills, key=lambda skill: (-skill.confidence, skill.canonical_name))
    parts.extend(join_non_empty([skill.canonical_name, skill.evidence], ": ") for skill in ordered)
    return truncate_for_embedding(join_non_empty(parts, "\n"), max_chars)


def build_experience_texts(cv: ParsedCV, *, max_chars: int) -> list[str]:
    """Return one fragment per experience bullet (title fallback when empty)."""
    fragments: list[str] = []
    for entry in cv.experiences:
        bullets = extract_bullets(entry.description)
        if bullets:
            fragments.extend(truncate_for_embedding(bullet, max_chars) for bullet in bullets)
            continue
        fragments.append(
            truncate_for_embedding(join_non_empty([entry.title, entry.description]), max_chars)
        )
    return _unique_fragments(fragments)


def build_project_text(project: ProjectEntry, *, max_chars: int) -> str:
    """Compose the text that represents one project.

    Shared with :class:`~app.matching.project_matcher.ProjectMatcher` so a
    project is described identically wherever it is compared.
    """
    parts: list[str | None] = [project.name, project.description]
    if project.technologies:
        parts.append(", ".join(project.technologies))
    return truncate_for_embedding(join_non_empty(parts), max_chars)


def build_project_texts(cv: ParsedCV, *, max_chars: int) -> list[str]:
    """Return one deduplicated fragment per project of the CV."""
    return _unique_fragments(
        build_project_text(project, max_chars=max_chars) for project in cv.projects
    )


class SemanticMatcher:
    """Runs the four comparisons of docs/scoring.md §2.3 and aggregates them.

    One instance per analysis: it holds the analysis-scoped
    :class:`~app.nlp.embedding_service.EmbeddingService` whose cache must die
    with the documents it encoded.
    """

    def __init__(
        self,
        *,
        embedding_service: EmbeddingService,
        settings: Settings | None = None,
    ) -> None:
        self._embedding = embedding_service
        self._settings = settings or get_settings()

    # ----------------------------------------------------------- public API
    def match(self, cv: ParsedCV, job: ParsedJobDescription) -> SemanticMatchResult:
        """Compare CV and posting section by section and aggregate the result."""
        max_chars = self._settings.max_embedding_chars
        responsibilities = build_responsibility_texts(job)
        role_text = build_job_role_text(job, responsibilities, max_chars=max_chars)
        technical_body = build_job_technical_body(job, responsibilities, max_chars=max_chars)

        pairs: list[SemanticPair] = []
        summary = self._summary_similarity(cv, role_text, pairs)
        experience = self._fragment_similarity(
            build_experience_texts(cv, max_chars=max_chars),
            responsibilities,
            EvidenceKind.EXPERIENCE,
            pairs,
        )
        projects = self._fragment_similarity(
            build_project_texts(cv, max_chars=max_chars),
            responsibilities,
            EvidenceKind.PROJECT,
            pairs,
        )
        skills = self._skills_similarity(cv, technical_body, pairs)

        contributions = [
            (weight, value)
            for weight, value in (
                (SUMMARY_WEIGHT, summary),
                (EXPERIENCE_WEIGHT, experience),
                (PROJECT_WEIGHT, projects),
                (SKILLS_CONTEXT_WEIGHT, skills),
            )
            if value is not None
        ]
        # Renormalisation over the available comparisons: a CV without a
        # projects section must not be punished for a missing 0.25 block.
        available_weight = sum(weight for weight, _ in contributions)
        aggregate = (
            sum(weight * value for weight, value in contributions) / available_weight
            if available_weight > 0.0
            else 0.0
        )
        comparisons_made = len(contributions)

        result = SemanticMatchResult(
            backend=self._embedding.backend.kind,
            model_name=self._embedding.backend.model_name,
            summary_vs_job_similarity=summary,
            experience_vs_responsibilities=experience,
            projects_vs_responsibilities=projects,
            skills_context_similarity=skills,
            aggregate_similarity=clamp_similarity(aggregate),
            calibrated_score=self._embedding.calibrated_score(aggregate),
            top_pairs=_top_pairs(pairs),
            comparisons_made=comparisons_made,
            confidence=self._confidence(comparisons_made),
        )
        logger.debug(
            "semantic_match_completed",
            extra={
                "comparisons": comparisons_made,
                "backend": self._embedding.backend.kind.value,
                "calibrated_score": result.calibrated_score,
                "pair_candidates": len(pairs),
            },
        )
        return result

    # ------------------------------------------------------- comparisons
    def _summary_similarity(
        self, cv: ParsedCV, role_text: str, pairs: list[SemanticPair]
    ) -> float | None:
        """CV summary against the role description; ``None`` when either is absent."""
        section = cv.section(CVSectionType.SUMMARY)
        if section is None or not role_text.strip():
            return None
        summary_text = truncate_for_embedding(
            section.content.strip(), self._settings.max_embedding_chars
        )
        if len(summary_text) < MIN_FRAGMENT_CHARS:
            return None
        similarity = clamp_similarity(self._embedding.similarity(summary_text, role_text))
        pairs.append(
            SemanticPair(
                cv_text=_excerpt(summary_text),
                job_text=_excerpt(role_text),
                similarity=similarity,
                cv_source=EvidenceKind.SUMMARY,
            )
        )
        return similarity

    def _skills_similarity(
        self, cv: ParsedCV, technical_body: str, pairs: list[SemanticPair]
    ) -> float | None:
        """Skill context against the posting's technical body."""
        skills_context = build_skills_context_text(cv, max_chars=self._settings.max_embedding_chars)
        if len(skills_context) < MIN_FRAGMENT_CHARS or len(technical_body) < MIN_FRAGMENT_CHARS:
            return None
        similarity = clamp_similarity(self._embedding.similarity(skills_context, technical_body))
        pairs.append(
            SemanticPair(
                cv_text=_excerpt(skills_context),
                job_text=_excerpt(technical_body),
                similarity=similarity,
                cv_source=EvidenceKind.SKILLS,
            )
        )
        return similarity

    def _fragment_similarity(
        self,
        queries: list[str],
        candidates: list[str],
        source: EvidenceKind,
        pairs: list[SemanticPair],
    ) -> float | None:
        """Mean-of-best similarity, plus the best partner of every fragment.

        Averaging each CV fragment's *best* responsibility keeps one long
        block from dominating, which a flat mean over the whole matrix would
        allow.
        """
        if not queries or not candidates:
            return None
        mean_best = self._embedding.mean_best_similarity(queries, candidates)
        if mean_best is None:
            return None
        # Re-uses the vectors cached by the call above; only the matmul repeats.
        matrix = self._embedding.similarity_matrix(queries, candidates)
        if matrix.size == 0:
            return None
        best_indices = np.argmax(matrix, axis=1)
        for row in range(matrix.shape[0]):
            column = int(best_indices[row])
            pairs.append(
                SemanticPair(
                    cv_text=_excerpt(queries[row]),
                    job_text=_excerpt(candidates[column]),
                    similarity=clamp_similarity(float(matrix[row][column])),
                    cv_source=source,
                )
            )
        return clamp_similarity(mean_best)

    # ------------------------------------------------------------ confidence
    def _confidence(self, comparisons_made: int) -> float:
        """Confidence in the aggregate: evidence breadth, capped by the backend."""
        index = min(comparisons_made, len(CONFIDENCE_BY_COMPARISONS) - 1)
        confidence = CONFIDENCE_BY_COMPARISONS[index]
        if self._embedding.backend.kind is EmbeddingBackendKind.LEXICAL_TFIDF:
            return min(confidence, LEXICAL_CONFIDENCE_CAP)
        return confidence


def _top_pairs(pairs: list[SemanticPair]) -> list[SemanticPair]:
    """Strongest observations first, with a deterministic tie-break."""
    ordered = sorted(pairs, key=lambda pair: (-pair.similarity, pair.cv_text, pair.job_text))
    return ordered[:TOP_PAIR_LIMIT]
