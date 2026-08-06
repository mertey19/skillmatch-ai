"""Taxonomy driven skill extraction with explicit overlap suppression.

Naive substring matching is the single biggest source of false positives in CV
parsing: ``C`` fires inside ``C++``, ``REST`` fires inside ``REST API`` and
``Go`` fires inside every English sentence. This module therefore scans each
sentence once, longest surface form first, and records the character spans it
has already claimed on the *folded* sentence. A shorter surface form that
lands inside a claimed span is discarded, so the longest legitimate phrase
always wins and a two letter token can never be harvested out of the middle of
a longer one.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.logging import get_logger
from app.domain.enums import CVSectionType, EvidenceKind, RequirementLevel
from app.nlp.taxonomy import AmbiguityRule, SkillDefinition, SkillTaxonomy, get_taxonomy
from app.nlp.text_preprocessor import fold, split_sentences
from app.privacy.pii_filter import PiiFilter
from app.schemas.cv import CVSection, Skill
from app.schemas.job import SkillRequirement

logger = get_logger(__name__)

#: Longest evidence excerpt persisted on a skill, in characters.
EVIDENCE_MAX_CHARS = 200

#: Base confidence per evidence location. A skill listed under "Yetkinlikler"
#: is a stronger signal than the same word appearing in a course title.
_BASE_CONFIDENCE: dict[EvidenceKind, float] = {
    EvidenceKind.SKILLS: 0.95,
    EvidenceKind.EXPERIENCE: 0.85,
    EvidenceKind.PROJECT: 0.85,
}
#: Confidence used for every evidence location not listed above.
_DEFAULT_BASE_CONFIDENCE = 0.70
#: Bonus granted for every occurrence beyond the first one.
_REPEAT_BONUS = 0.03
#: Extraction alone can never reach certainty, however often a term repeats.
_MAX_CONFIDENCE = 0.98
#: Soft skills are self-declared and unverifiable, so they stay below this.
_SOFT_SKILL_CEILING = 0.80

#: Where a CV section's hits are attributed in the evidence model.
_SECTION_EVIDENCE: dict[CVSectionType, EvidenceKind] = {
    CVSectionType.SUMMARY: EvidenceKind.SUMMARY,
    CVSectionType.SKILLS: EvidenceKind.SKILLS,
    CVSectionType.EXPERIENCE: EvidenceKind.EXPERIENCE,
    CVSectionType.INTERNSHIP: EvidenceKind.EXPERIENCE,
    CVSectionType.PROJECTS: EvidenceKind.PROJECT,
    CVSectionType.EDUCATION: EvidenceKind.EDUCATION,
    CVSectionType.CERTIFICATIONS: EvidenceKind.CERTIFICATION,
}

#: Characters that may continue a technical word. A surface form glued to one
#: of these is part of a longer word and must not be reported.
_WORD_CONTINUATION = "0-9a-z_+#"
#: Boundary class used on the symbol side of forms such as ``C++`` or ``C#``:
#: a trailing digit there is a standard version suffix (``C++11``, ``C#9``),
#: not the start of an unrelated word.
_SYMBOL_CONTINUATION = "a-z_+#"


@functools.lru_cache(maxsize=2048)
def _surface_pattern(key: str) -> re.Pattern[str]:
    """Compile a boundary aware pattern for one folded taxonomy surface form.

    ``\\b`` is unusable here because ``+`` and ``#`` are not word characters,
    which would make ``C++`` unmatchable; explicit look-around classes give the
    same protection while keeping symbol-suffixed names intact.
    """
    head = _WORD_CONTINUATION if key[:1].isalnum() else _SYMBOL_CONTINUATION
    tail = _WORD_CONTINUATION if key[-1:].isalnum() else _SYMBOL_CONTINUATION
    return re.compile(f"(?<![{head}]){re.escape(key)}(?![{tail}])")


@dataclass(frozen=True, slots=True)
class SkillOccurrence:
    """One concrete mention of a taxonomy skill inside a single sentence."""

    definition: SkillDefinition
    surface_form: str
    sentence: str
    evidence_kind: EvidenceKind
    confidence: float


@dataclass(frozen=True, slots=True)
class _Aggregate:
    """All mentions of one canonical skill collapsed into a single record."""

    best: SkillOccurrence
    occurrences: int
    confidence: float


class SkillExtractor:
    """Finds taxonomy skills in CV sections and in job posting text.

    The extractor is stateless between calls and therefore safe to share, but
    it is cheap enough to construct per analysis.
    """

    def __init__(self, taxonomy: SkillTaxonomy | None = None) -> None:
        self._taxonomy = taxonomy or get_taxonomy()
        self._pii = PiiFilter()

    # ----------------------------------------------------------- public API
    def extract_from_cv(self, sections: list[CVSection]) -> list[Skill]:
        """Extract skills from classified CV sections.

        Ambiguous short forms are resolved against the *whole* CV, not the
        single section, because the disambiguating context ("gömülü sistemler"
        for ``C``) usually sits in a different block than the term itself.
        """
        document = "\n".join(section.content for section in sections)
        context_cache: dict[str, bool] = {}
        occurrences: list[SkillOccurrence] = []
        for section in sections:
            evidence_kind = _SECTION_EVIDENCE.get(section.section_type, EvidenceKind.OTHER)
            occurrences.extend(self._scan(section.content, evidence_kind, document, context_cache))
        skills = self._to_skills(occurrences)
        logger.debug(
            "cv_skills_extracted",
            extra={"section_count": len(sections), "skill_count": len(skills)},
        )
        return skills

    def extract_from_text(self, text: str, evidence_kind: EvidenceKind) -> list[Skill]:
        """Extract skills from a free-form block attributed to ``evidence_kind``."""
        occurrences = self._scan(text, evidence_kind, text, {})
        return self._to_skills(occurrences)

    def find_requirements(self, text: str, level: RequirementLevel) -> list[SkillRequirement]:
        """Extract the skills a job posting block demands at ``level``."""
        occurrences = self._scan(text, EvidenceKind.OTHER, text, {})
        return [
            SkillRequirement(
                canonical_name=item.best.definition.canonical_name,
                surface_form=item.best.surface_form,
                category=item.best.definition.category,
                requirement_level=level,
                confidence=item.confidence,
                evidence=self._evidence(item.best.sentence),
            )
            for item in self._aggregate(occurrences)
        ]

    # -------------------------------------------------------------- scanning
    def _scan(
        self,
        text: str,
        evidence_kind: EvidenceKind,
        document: str,
        context_cache: dict[str, bool],
    ) -> list[SkillOccurrence]:
        """Scan every sentence of ``text`` and return the surviving mentions."""
        if not text.strip():
            return []
        base_confidence = _BASE_CONFIDENCE.get(evidence_kind, _DEFAULT_BASE_CONFIDENCE)
        found: list[SkillOccurrence] = []
        for sentence in split_sentences(text):
            found.extend(
                self._scan_sentence(
                    sentence, evidence_kind, base_confidence, document, context_cache
                )
            )
        return found

    def _scan_sentence(
        self,
        sentence: str,
        evidence_kind: EvidenceKind,
        base_confidence: float,
        document: str,
        context_cache: dict[str, bool],
    ) -> list[SkillOccurrence]:
        """Greedy longest-first scan of one sentence with span claiming."""
        folded = fold(sentence)
        if any(marker in folded for marker in self._taxonomy.negative_contexts):
            # A sentence stating that a technology is *not* wanted must not
            # contribute that technology to the profile.
            return []

        # ``fold`` is a per-character mapping for every alphabet we support, so
        # equal lengths mean the folded offsets address the original sentence.
        offsets_aligned = len(folded) == len(sentence)
        claimed: list[tuple[int, int]] = []
        hits: list[tuple[int, SkillOccurrence]] = []

        for key, definition in self._taxonomy.scan_order:
            if key not in folded:
                continue
            for match in _surface_pattern(key).finditer(folded):
                start, end = match.span()
                if any(
                    start < claimed_end and claimed_start < end
                    for claimed_start, claimed_end in claimed
                ):
                    continue
                rule = self._taxonomy.ambiguity_rule(key)
                if rule is not None and not self._context_allows(rule, document, context_cache):
                    continue
                claimed.append((start, end))
                surface = sentence[start:end] if offsets_aligned else key
                hits.append(
                    (
                        start,
                        SkillOccurrence(
                            definition=definition,
                            surface_form=surface,
                            sentence=sentence,
                            evidence_kind=evidence_kind,
                            confidence=base_confidence,
                        ),
                    )
                )

        hits.sort(key=lambda item: item[0])
        return [occurrence for _, occurrence in hits]

    def _context_allows(
        self,
        rule: AmbiguityRule,
        document: str,
        context_cache: dict[str, bool],
    ) -> bool:
        """Memoised check of an ambiguity rule against the whole document."""
        cached = context_cache.get(rule.term)
        if cached is None:
            cached = rule.is_satisfied(document)
            context_cache[rule.term] = cached
        return cached

    # ------------------------------------------------------------ aggregation
    def _aggregate(self, occurrences: Sequence[SkillOccurrence]) -> list[_Aggregate]:
        """Collapse mentions per canonical name, keeping the strongest evidence."""
        buckets: dict[str, list[SkillOccurrence]] = {}
        for occurrence in occurrences:
            buckets.setdefault(occurrence.definition.canonical_name, []).append(occurrence)

        aggregates: list[_Aggregate] = []
        for mentions in buckets.values():
            # ``max`` keeps the first maximal element, i.e. document order.
            best = max(mentions, key=lambda item: item.confidence)
            count = len(mentions)
            confidence = min(_MAX_CONFIDENCE, best.confidence + _REPEAT_BONUS * (count - 1))
            if best.definition.is_soft_skill:
                confidence = min(confidence, _SOFT_SKILL_CEILING)
            aggregates.append(
                _Aggregate(best=best, occurrences=count, confidence=round(confidence, 4))
            )

        aggregates.sort(key=lambda item: (-item.confidence, item.best.definition.canonical_name))
        return aggregates

    def _to_skills(self, occurrences: Sequence[SkillOccurrence]) -> list[Skill]:
        return [
            Skill(
                canonical_name=item.best.definition.canonical_name,
                surface_form=item.best.surface_form,
                category=item.best.definition.category,
                confidence=item.confidence,
                evidence_kind=item.best.evidence_kind,
                evidence=self._evidence(item.best.sentence),
                occurrences=item.occurrences,
            )
            for item in self._aggregate(occurrences)
        ]

    def _evidence(self, sentence: str) -> str | None:
        """Return a short, PII-free quote that justifies the extraction."""
        excerpt = self._pii.redact_excerpt(sentence, max_chars=EVIDENCE_MAX_CHARS).strip()
        return excerpt or None
