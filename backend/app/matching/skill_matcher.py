"""Skill-level matching between a parsed CV and a parsed job posting.

Matching runs as a strict cascade of six techniques, strongest first, so the
reported :class:`MatchType` names the *best* evidence that exists rather than
the first technique that happened to fire. A hit can never claim more
confidence than the ceiling of the technique that produced it
(``MATCH_TYPE_CEILING``): a fuzzy string hit is not as trustworthy as canonical
identity, however high its raw ratio looks.

Only the semantic technique needs the embedding model, so it is deferred until
every cheap technique has been exhausted and then executed as a *single*
batched similarity matrix covering all still-unmatched requirements against all
CV skills — never one model call per pair.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from rapidfuzz import fuzz

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.domain.enums import (
    MATCH_TYPE_CEILING,
    MatchType,
    RequirementLevel,
    SkillCategory,
    SkillMatchStatus,
)
from app.nlp.embedding_service import EmbeddingService
from app.nlp.taxonomy import SkillTaxonomy, get_taxonomy
from app.nlp.text_preprocessor import content_tokens, fold, normalize_term, squash, tokenize
from app.schemas.cv import ParsedCV, Skill
from app.schemas.job import ParsedJobDescription, SkillRequirement
from app.schemas.matching import SkillMatch, SkillMatchReport

logger = get_logger(__name__)

#: How many "extra strengths" of the CV are reported alongside the requirements.
MAX_ADDITIONAL_CV_SKILLS = 25

#: Raw similarity attributed to a deterministic (non-scored) technique. The
#: technique ceiling, not this value, is what limits such a match.
DETERMINISTIC_SIMILARITY = 1.0

_Probe = Callable[[SkillRequirement, Skill], float | None]


def _comparison_tokens(value: str) -> frozenset[str]:
    """Token set used for containment tests, keeping ``c++``-style forms intact."""
    tokens = content_tokens(value)
    if not tokens:
        # Single-letter skills ("R", "C") are dropped by ``content_tokens``.
        tokens = tokenize(value)
    return frozenset(tokens)


@dataclass(frozen=True, slots=True)
class _Candidate:
    """A CV skill proposed for a requirement by one technique of the cascade."""

    cv_skill: Skill
    cv_index: int
    match_type: MatchType
    raw_similarity: float

    @property
    def confidence(self) -> float:
        """Technique-capped similarity, damped by how sure the CV evidence was.

        The square root keeps a weak-but-real CV mention from collapsing the
        match entirely while still separating it from a certain one.
        """
        capped = min(self.raw_similarity, MATCH_TYPE_CEILING[self.match_type])
        value = capped * math.sqrt(max(0.0, self.cv_skill.confidence))
        return max(0.0, min(1.0, value))


class SkillMatcher:
    """Maps every job skill requirement onto the strongest CV evidence for it."""

    def __init__(
        self,
        *,
        embedding_service: EmbeddingService,
        taxonomy: SkillTaxonomy | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._embedding_service = embedding_service
        self._taxonomy = taxonomy or get_taxonomy()
        self._settings = settings or get_settings()
        #: Cheap techniques, strongest first. The semantic technique is not in
        #: this table because it is answered in one batched matrix instead.
        self._probes: tuple[tuple[MatchType, _Probe], ...] = (
            (MatchType.EXACT, self._probe_canonical),
            (MatchType.NORMALIZED, self._probe_normalized),
            (MatchType.ALIAS, self._probe_alias),
            (MatchType.TOKEN, self._probe_token),
            (MatchType.FUZZY, self._probe_fuzzy),
        )

    # ----------------------------------------------------------------- public
    def match(self, cv: ParsedCV, job: ParsedJobDescription) -> SkillMatchReport:
        """Compare every requirement of ``job`` against the skills found in ``cv``."""
        cv_skills = list(cv.skills)
        requirements = self._collect_requirements(job)

        candidates: dict[int, _Candidate] = {}
        pending: list[int] = []
        for index, (_, requirement) in enumerate(requirements):
            found = self._best_lexical_candidate(requirement, cv_skills)
            if found is None:
                pending.append(index)
            else:
                candidates[index] = found
        candidates.update(self._semantic_candidates(requirements, pending, cv_skills))

        buckets: dict[tuple[RequirementLevel, SkillMatchStatus], list[SkillMatch]] = {
            (level, status): []
            for level in (RequirementLevel.REQUIRED, RequirementLevel.PREFERRED)
            for status in SkillMatchStatus
        }
        consumed: set[int] = set()
        for index, (level, requirement) in enumerate(requirements):
            candidate = candidates.get(index)
            skill_match, used_index = self._build_match(requirement, level, candidate)
            buckets[(level, skill_match.status)].append(skill_match)
            if used_index is not None:
                consumed.add(used_index)

        report = SkillMatchReport(
            matched_required=self._ordered(
                buckets[(RequirementLevel.REQUIRED, SkillMatchStatus.MATCHED)]
            ),
            partial_required=self._ordered(
                buckets[(RequirementLevel.REQUIRED, SkillMatchStatus.PARTIAL)]
            ),
            missing_required=self._ordered(
                buckets[(RequirementLevel.REQUIRED, SkillMatchStatus.MISSING)]
            ),
            matched_preferred=self._ordered(
                buckets[(RequirementLevel.PREFERRED, SkillMatchStatus.MATCHED)]
            ),
            partial_preferred=self._ordered(
                buckets[(RequirementLevel.PREFERRED, SkillMatchStatus.PARTIAL)]
            ),
            missing_preferred=self._ordered(
                buckets[(RequirementLevel.PREFERRED, SkillMatchStatus.MISSING)]
            ),
            additional_cv_skills=self._additional_cv_skills(cv_skills, requirements, consumed),
        )
        logger.info(
            "skill_match_completed",
            extra={
                "requirement_count": len(requirements),
                "cv_skill_count": len(cv_skills),
                "semantic_candidates": len(pending),
                "matched_required": len(report.matched_required),
                "partial_required": len(report.partial_required),
                "missing_required": len(report.missing_required),
                "additional_cv_skills": len(report.additional_cv_skills),
            },
        )
        return report

    # ----------------------------------------------------------- requirements
    @staticmethod
    def _collect_requirements(
        job: ParsedJobDescription,
    ) -> list[tuple[RequirementLevel, SkillRequirement]]:
        """Flatten the posting's requirements, required first, deduplicated.

        List membership — not ``SkillRequirement.requirement_level`` — decides
        the level, and a canonical skill demanded twice is scored once so a
        repeated mention cannot inflate the denominator of the skill score.
        """
        collected: list[tuple[RequirementLevel, SkillRequirement]] = []
        seen: set[str] = set()
        for level, items in (
            (RequirementLevel.REQUIRED, job.required_skills),
            (RequirementLevel.PREFERRED, job.preferred_skills),
        ):
            for requirement in items:
                if requirement.canonical_name in seen:
                    continue
                seen.add(requirement.canonical_name)
                collected.append((level, requirement))
        return collected

    # -------------------------------------------------------------- cascade
    def _best_lexical_candidate(
        self, requirement: SkillRequirement, cv_skills: list[Skill]
    ) -> _Candidate | None:
        """Run techniques 1-5 in order and return the first tier that produced a hit."""
        for match_type, probe in self._probes:
            tier: list[_Candidate] = []
            for index, cv_skill in enumerate(cv_skills):
                raw = probe(requirement, cv_skill)
                if raw is not None:
                    tier.append(_Candidate(cv_skill, index, match_type, raw))
            if tier:
                return min(tier, key=self._candidate_order)
        return None

    @staticmethod
    def _candidate_order(candidate: _Candidate) -> tuple[float, float, str, str, int]:
        """Deterministic ranking key: strongest first, canonical name breaks ties."""
        return (
            -candidate.raw_similarity,
            -candidate.cv_skill.confidence,
            candidate.cv_skill.canonical_name,
            candidate.cv_skill.surface_form,
            candidate.cv_index,
        )

    @staticmethod
    def _probe_canonical(requirement: SkillRequirement, cv_skill: Skill) -> float | None:
        """Technique 1: both sides resolved to the same taxonomy entry."""
        if requirement.canonical_name and requirement.canonical_name == cv_skill.canonical_name:
            return DETERMINISTIC_SIMILARITY
        return None

    @staticmethod
    def _probe_normalized(requirement: SkillRequirement, cv_skill: Skill) -> float | None:
        """Technique 2: the surface forms agree once punctuation noise is removed."""
        key = normalize_term(requirement.surface_form)
        if key and key == normalize_term(cv_skill.surface_form):
            return DETERMINISTIC_SIMILARITY
        return None

    def _probe_alias(self, requirement: SkillRequirement, cv_skill: Skill) -> float | None:
        """Technique 3: the taxonomy (or separator-free squashing) unites the terms."""
        requirement_definition = self._taxonomy.by_canonical(
            requirement.canonical_name
        ) or self._taxonomy.resolve(requirement.surface_form)
        cv_definition = self._taxonomy.by_canonical(
            cv_skill.canonical_name
        ) or self._taxonomy.resolve(cv_skill.surface_form)

        if (
            requirement_definition is not None
            and cv_definition is not None
            and requirement_definition.canonical_name == cv_definition.canonical_name
        ):
            return DETERMINISTIC_SIMILARITY

        requirement_squashed = squash(requirement.surface_form)
        cv_squashed = squash(cv_skill.surface_form)
        if requirement_squashed and requirement_squashed == cv_squashed:
            return DETERMINISTIC_SIMILARITY
        if cv_definition is not None and (
            normalize_term(requirement.surface_form) in cv_definition.keys
            or (requirement_squashed and requirement_squashed in cv_definition.squashed_keys)
        ):
            return DETERMINISTIC_SIMILARITY
        if requirement_definition is not None and (
            normalize_term(cv_skill.surface_form) in requirement_definition.keys
            or (cv_squashed and cv_squashed in requirement_definition.squashed_keys)
        ):
            return DETERMINISTIC_SIMILARITY
        return None

    @staticmethod
    def _probe_token(requirement: SkillRequirement, cv_skill: Skill) -> float | None:
        """Technique 4: one term's tokens are fully contained in the other's."""
        requirement_tokens = _comparison_tokens(requirement.surface_form)
        cv_tokens = _comparison_tokens(cv_skill.surface_form)
        if not requirement_tokens or not cv_tokens:
            return None
        if requirement_tokens <= cv_tokens or cv_tokens <= requirement_tokens:
            return DETERMINISTIC_SIMILARITY
        return None

    def _probe_fuzzy(self, requirement: SkillRequirement, cv_skill: Skill) -> float | None:
        """Technique 5: accent-folded RapidFuzz ``token_set_ratio`` above the threshold."""
        left = fold(requirement.surface_form)
        right = fold(cv_skill.surface_form)
        if not left or not right:
            return None
        ratio = float(fuzz.token_set_ratio(left, right)) / 100.0
        return ratio if ratio >= self._settings.fuzzy_match_threshold else None

    # -------------------------------------------------------------- semantic
    @staticmethod
    def _embedding_label(canonical_name: str, category: SkillCategory) -> str:
        """Disambiguating text fed to the model, e.g. ``"Keras (Deep Learning)"``."""
        return f"{canonical_name} ({category.value})"

    @staticmethod
    def _bare_label(canonical_name: str, surface_form: str, category: SkillCategory) -> str:
        """The skill name on its own, used to corroborate a labelled hit.

        Guaranteed non-blank so that ``similarity_matrix`` — which silently
        drops blank entries — cannot shift the row/column alignment.
        """
        for candidate in (canonical_name, surface_form):
            if candidate.strip():
                return candidate.strip()
        return category.value

    def _semantic_candidates(
        self,
        requirements: list[tuple[RequirementLevel, SkillRequirement]],
        pending: list[int],
        cv_skills: list[Skill],
    ) -> dict[int, _Candidate]:
        """Technique 6, answered for every unmatched requirement in one matrix call.

        The gate and the reported similarity are the contract's
        ``"<canonical> (<category>)"`` comparison. A second, purely negative
        check runs alongside it: the bare skill names must clear the same
        threshold. Without it the shared ``" (<category>)"`` suffix carries the
        cosine on its own — measured on the lexical backend, ``"Rust"`` and
        ``"Python"`` land at 0.79 purely because both end in
        ``" (Programming Languages)"``, which would report an unrelated skill as
        matched. The corroboration can only reject a pair, never promote one.
        Both comparisons ride in the same stacked matrix, so this still costs
        exactly one model call.
        """
        if not pending or not cv_skills:
            return {}

        pending_requirements = [requirements[index][1] for index in pending]
        requirement_labels = [
            self._embedding_label(requirement.canonical_name, requirement.category)
            for requirement in pending_requirements
        ]
        cv_labels = [
            self._embedding_label(skill.canonical_name, skill.category) for skill in cv_skills
        ]
        requirement_names = [
            self._bare_label(
                requirement.canonical_name, requirement.surface_form, requirement.category
            )
            for requirement in pending_requirements
        ]
        cv_names = [
            self._bare_label(skill.canonical_name, skill.surface_form, skill.category)
            for skill in cv_skills
        ]

        rows = len(requirement_labels)
        columns = len(cv_labels)
        matrix = self._embedding_service.similarity_matrix(
            [*requirement_labels, *requirement_names], [*cv_labels, *cv_names]
        )
        if matrix.shape != (2 * rows, 2 * columns):
            logger.warning(
                "semantic_skill_matrix_shape_mismatch",
                extra={
                    "expected_rows": 2 * rows,
                    "expected_columns": 2 * columns,
                    "actual_shape": tuple(int(size) for size in matrix.shape),
                },
            )
            return {}
        labelled = matrix[:rows, :columns]
        bare = matrix[rows:, columns:]

        threshold = self._settings.semantic_match_threshold
        # Below every possible cosine value, so a vetoed column can never win.
        rejected = -1.0
        found: dict[int, _Candidate] = {}
        for row, requirement_index in enumerate(pending):
            scores = np.where(bare[row] >= threshold, labelled[row], rejected)
            column = int(np.argmax(scores))
            score = float(scores[column])
            if score >= threshold:
                found[requirement_index] = _Candidate(
                    cv_skill=cv_skills[column],
                    cv_index=column,
                    match_type=MatchType.SEMANTIC,
                    raw_similarity=score,
                )
        return found

    # --------------------------------------------------------------- results
    def _build_match(
        self,
        requirement: SkillRequirement,
        level: RequirementLevel,
        candidate: _Candidate | None,
    ) -> tuple[SkillMatch, int | None]:
        """Turn a candidate into a :class:`SkillMatch` and report the CV skill it used."""
        confidence = candidate.confidence if candidate is not None else 0.0
        status = SkillMatchStatus.MISSING
        if candidate is not None and confidence > 0.0:
            if confidence >= self._settings.skill_match_threshold:
                status = SkillMatchStatus.MATCHED
            elif confidence >= self._settings.partial_match_threshold:
                status = SkillMatchStatus.PARTIAL

        if candidate is None or status is SkillMatchStatus.MISSING:
            # A rejected candidate must leave no trace: the CV skill it pointed
            # at is not evidence for this requirement and stays available as an
            # "additional" strength.
            missing = SkillMatch(
                canonical_skill=requirement.canonical_name,
                job_skill=requirement.surface_form,
                cv_skill=None,
                category=requirement.category,
                requirement_level=level,
                status=SkillMatchStatus.MISSING,
                match_type=None,
                confidence=0.0,
                evidence=None,
                evidence_kind=None,
            )
            return missing, None

        return (
            SkillMatch(
                canonical_skill=requirement.canonical_name,
                job_skill=requirement.surface_form,
                cv_skill=candidate.cv_skill.surface_form,
                category=requirement.category,
                requirement_level=level,
                status=status,
                match_type=candidate.match_type,
                confidence=round(confidence, 4),
                evidence=candidate.cv_skill.evidence,
                evidence_kind=candidate.cv_skill.evidence_kind,
            ),
            candidate.cv_index,
        )

    @staticmethod
    def _ordered(matches: list[SkillMatch]) -> list[SkillMatch]:
        return sorted(matches, key=lambda item: (-item.confidence, item.canonical_skill))

    def _additional_cv_skills(
        self,
        cv_skills: list[Skill],
        requirements: list[tuple[RequirementLevel, SkillRequirement]],
        consumed: set[int],
    ) -> list[SkillMatch]:
        """Technical CV skills the posting never asked for, strongest first."""
        requested = {requirement.canonical_name for _, requirement in requirements}
        extras = [
            skill
            for index, skill in enumerate(cv_skills)
            if index not in consumed
            and skill.canonical_name not in requested
            and skill.category is not SkillCategory.SOFT_SKILLS
        ]
        extras.sort(key=lambda skill: (-skill.confidence, skill.canonical_name))
        return [
            SkillMatch(
                canonical_skill=skill.canonical_name,
                # The posting has no counterpart term; mirroring the canonical
                # name keeps this required field meaningful for the UI.
                job_skill=skill.canonical_name,
                cv_skill=skill.surface_form,
                category=skill.category,
                requirement_level=RequirementLevel.UNSPECIFIED,
                status=SkillMatchStatus.MATCHED,
                match_type=None,
                confidence=skill.confidence,
                evidence=skill.evidence,
                evidence_kind=skill.evidence_kind,
            )
            for skill in extras[:MAX_ADDITIONAL_CV_SKILLS]
        ]
