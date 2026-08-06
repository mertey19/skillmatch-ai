"""Project relevance scoring — ``docs/scoring.md`` §2.7.

    score = 100 x (0.6 x calibrated_best_similarity + 0.4 x technology_overlap)

Projects are the strongest evidence a junior candidate can offer, but only when
they are close to what the posting asks for. Two independent signals are used
on purpose: the calibrated semantic distance between the best project and the
responsibilities, and the hard set overlap between the technologies the
projects used and the skills the posting demands. A project that merely
mentions the right words scores on one term only.

A CV without a projects section yields ``has_projects=False`` with score and
confidence ``0.0`` so the score calculator can drop the component instead of
counting a missing section as a zero. Confidence is likewise ``0.0`` when the
posting offers neither responsibilities nor skills — nothing was comparable.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.domain.enums import EmbeddingBackendKind
from app.matching.semantic_matcher import (
    build_job_technical_body,
    build_project_text,
    build_responsibility_texts,
    clamp_similarity,
)
from app.nlp.embedding_service import EmbeddingService
from app.nlp.text_preprocessor import fold, squash
from app.schemas.cv import ParsedCV, ProjectEntry
from app.schemas.job import ParsedJobDescription, SkillRequirement
from app.schemas.matching import ProjectRelevanceItem, ProjectRelevanceResult

logger = get_logger(__name__)

#: Share of the score carried by the semantic distance (docs/scoring.md §2.7).
SIMILARITY_WEIGHT = 0.6
#: Share of the score carried by the technology overlap.
TECHNOLOGY_WEIGHT = 0.4
#: Compute guard: no CV needs more than this many project blocks scored.
MAX_PROJECTS = 25
#: Trust in the semantic term with a transformer backend.
SIMILARITY_TERM_CONFIDENCE = 0.85
#: docs/scoring.md §2.3 — the lexical fallback caps every embedding signal.
LEXICAL_SIMILARITY_TERM_CONFIDENCE = 0.45
#: Trust in the overlap term: an exact canonical set intersection, no guessing.
TECHNOLOGY_TERM_CONFIDENCE = 0.95


class ProjectMatcher:
    """Scores how well the CV's projects support the posting.

    One instance per analysis; it shares the analysis-scoped embedding service
    (and therefore its cache) with the other matchers.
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
    def match(self, cv: ParsedCV, job: ParsedJobDescription) -> ProjectRelevanceResult:
        """Compare every project against the posting and combine both signals."""
        projects = cv.projects[:MAX_PROJECTS]
        if not projects:
            return ProjectRelevanceResult(score=0.0, confidence=0.0, has_projects=False)

        max_chars = self._settings.max_embedding_chars
        targets = self._job_targets(job, max_chars=max_chars)
        texts = [build_project_text(project, max_chars=max_chars) for project in projects]
        similarities = self._best_similarities(texts, targets)

        skill_index = _job_skill_index(job)
        items: list[ProjectRelevanceItem] = []
        covered: set[str] = set()
        for project, similarity in zip(projects, similarities, strict=True):
            shared = _shared_technologies(project, skill_index)
            covered.update(shared)
            items.append(
                ProjectRelevanceItem(
                    project_name=project.name,
                    # 0.0 rather than None: the schema needs a number, and the
                    # component confidence already reports the missing signal.
                    similarity=similarity if similarity is not None else 0.0,
                    shared_technologies=shared,
                    has_quantified_outcome=project.has_quantified_outcome,
                )
            )

        measured = [value for value in similarities if value is not None]
        best_similarity = max(measured) if measured else None
        denominator = _overlap_denominator(job)
        overlap_ratio = min(1.0, len(covered) / denominator) if denominator else 0.0

        similarity_term = (
            self._embedding.calibrate(best_similarity) if best_similarity is not None else 0.0
        )
        score = 100.0 * (SIMILARITY_WEIGHT * similarity_term + TECHNOLOGY_WEIGHT * overlap_ratio)
        result = ProjectRelevanceResult(
            items=_ordered_items(items),
            best_similarity=best_similarity,
            technology_overlap_ratio=round(overlap_ratio, 4),
            score=round(min(100.0, max(0.0, score)), 2),
            confidence=self._confidence(
                similarity_available=best_similarity is not None,
                overlap_available=denominator > 0,
            ),
            has_projects=True,
        )
        logger.debug(
            "project_match_completed",
            extra={
                "projects": len(items),
                "job_targets": len(targets),
                "shared_technologies": len(covered),
                "score": result.score,
            },
        )
        return result

    # ------------------------------------------------------------- internals
    def _job_targets(self, job: ParsedJobDescription, *, max_chars: int) -> list[str]:
        """Fragments a project is compared against.

        Responsibilities describe the work, so they are the natural target.
        Postings that list none fall back to their technical body, which is the
        only remaining statement of what the role is about.
        """
        responsibilities = build_responsibility_texts(job)
        if responsibilities:
            return responsibilities
        technical_body = build_job_technical_body(job, [], max_chars=max_chars)
        return [technical_body] if technical_body.strip() else []

    def _best_similarities(self, texts: list[str], targets: list[str]) -> list[float | None]:
        """Best target similarity per project, aligned with ``texts``."""
        usable = [index for index, text in enumerate(texts) if text.strip()]
        results: list[float | None] = [None] * len(texts)
        if not usable or not targets:
            return results
        matrix = self._embedding.similarity_matrix([texts[index] for index in usable], targets)
        if matrix.size == 0:
            return results
        maxima = np.max(matrix, axis=1)
        for row, index in enumerate(usable):
            results[index] = clamp_similarity(float(maxima[row]))
        return results

    def _confidence(self, *, similarity_available: bool, overlap_available: bool) -> float:
        """Confidence of the component: per-term trust, weighted as in the score.

        Weights are not renormalised when a term is missing — a score built on
        one of the two signals genuinely deserves less trust.
        """
        confidence = 0.0
        if similarity_available:
            confidence += SIMILARITY_WEIGHT * self._similarity_term_confidence()
        if overlap_available:
            confidence += TECHNOLOGY_WEIGHT * TECHNOLOGY_TERM_CONFIDENCE
        return round(min(1.0, confidence), 4)

    def _similarity_term_confidence(self) -> float:
        """Trust in the embedding-derived term, given the active backend."""
        if self._embedding.backend.kind is EmbeddingBackendKind.LEXICAL_TFIDF:
            return LEXICAL_SIMILARITY_TERM_CONFIDENCE
        return SIMILARITY_TERM_CONFIDENCE


def _ordered_items(items: list[ProjectRelevanceItem]) -> list[ProjectRelevanceItem]:
    """Most relevant project first, with a deterministic tie-break."""
    return sorted(items, key=lambda item: (-item.similarity, item.project_name or ""))


def _job_skill_index(job: ParsedJobDescription) -> dict[str, str]:
    """Map every lookup key of a demanded skill onto its canonical name.

    Both the folded and the separator-free key are registered so a project that
    recorded ``NodeJS`` still meets a posting that asked for ``Node.js``.
    """
    index: dict[str, str] = {}
    for requirement in job.all_skills:
        canonical = requirement.canonical_name.strip()
        if not canonical:
            continue
        for term in (canonical, requirement.surface_form):
            for key in (fold(term), squash(term)):
                if key:
                    index.setdefault(key, canonical)
    return index


def _shared_technologies(project: ProjectEntry, skill_index: dict[str, str]) -> list[str]:
    """Canonical names of the demanded skills this project actually used."""
    found: set[str] = set()
    for technology in project.technologies:
        for key in (fold(technology), squash(technology)):
            canonical = skill_index.get(key)
            if canonical is not None:
                found.add(canonical)
                break
    return sorted(found)


def _overlap_denominator(job: ParsedJobDescription) -> int:
    """Number of skills the overlap ratio is measured against.

    The required skills define the bar. A posting that only lists preferred
    skills would divide by zero, so its preferred set is used instead; a
    posting with no skills at all yields ``0`` and disables the term.
    """
    required = _canonical_names(job.required_skills)
    if required:
        return len(required)
    return len(_canonical_names(job.all_skills))


def _canonical_names(requirements: Sequence[SkillRequirement]) -> set[str]:
    return {
        requirement.canonical_name.strip()
        for requirement in requirements
        if requirement.canonical_name.strip()
    }
