"""Resolving the skills a posting demands and the vocabulary of its domain."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from app.domain.enums import Language, RequirementLevel
from app.nlp.keyword_extractor import KeywordExtractor
from app.nlp.section_detector import HeadingVocabulary
from app.nlp.skill_extractor import SkillExtractor
from app.nlp.text_preprocessor import content_tokens
from app.parsers.job.blocks import Block, Item
from app.parsers.job.text import marker_words, unique_folded
from app.privacy.pii_filter import (
    ADDRESS_PLACEHOLDER,
    BIRTH_DATE_PLACEHOLDER,
    DEMOGRAPHIC_PLACEHOLDER,
    EMAIL_PLACEHOLDER,
    IDENTITY_PLACEHOLDER,
    PHONE_PLACEHOLDER,
    URL_PLACEHOLDER,
)
from app.schemas.job import SkillRequirement

# ------------------------------------------------------------------- tuning
#: Which level survives when one skill is demanded twice.
_LEVEL_PRIORITY: Mapping[RequirementLevel, int] = {
    RequirementLevel.REQUIRED: 2,
    RequirementLevel.PREFERRED: 1,
    RequirementLevel.UNSPECIFIED: 0,
}

#: Candidates requested before the taxonomy skills are filtered out of them.
KEYWORD_CANDIDATE_LIMIT = 40
KEYWORD_LIMIT = 25
MAX_DOMAIN_KEYWORDS = 30

#: Tokens the PII filter leaves behind. Mirrors the set in ``cv_parser``: both
#: parsers publish a vocabulary, and a placeholder is not part of one.
PLACEHOLDER_TOKENS: frozenset[str] = frozenset(
    token
    for placeholder in (
        EMAIL_PLACEHOLDER,
        PHONE_PLACEHOLDER,
        URL_PLACEHOLDER,
        ADDRESS_PLACEHOLDER,
        IDENTITY_PLACEHOLDER,
        BIRTH_DATE_PLACEHOLDER,
        DEMOGRAPHIC_PLACEHOLDER,
    )
    for token in content_tokens(placeholder)
)


class SkillResolver:
    """Turns the items of a posting into skill demands and keywords."""

    def __init__(
        self,
        skill_extractor: SkillExtractor,
        keyword_extractor: KeywordExtractor,
        vocabulary: HeadingVocabulary,
    ) -> None:
        self._skills = skill_extractor
        self._keywords = keyword_extractor
        markers = vocabulary.requirement_markers
        self._marker_stop_words = marker_words(
            (
                *markers.get(RequirementLevel.REQUIRED, ()),
                *markers.get(RequirementLevel.PREFERRED, ()),
                *(value for values in vocabulary.education_markers.values() for value in values),
            )
        )

    def drafts(self, items: Sequence[Item]) -> dict[str, SkillRequirement]:
        """Collect one requirement per canonical skill, strongest level wins."""
        merged: dict[str, SkillRequirement] = {}
        for item in items:
            for requirement in self._skills.find_requirements(item.text, item.level):
                current = merged.get(requirement.canonical_name)
                merged[requirement.canonical_name] = (
                    requirement if current is None else _stronger(current, requirement)
                )
        return merged

    def domain_keywords(
        self,
        blocks: Sequence[Block],
        text: str,
        language: Language,
        unclassified: Sequence[SkillRequirement],
    ) -> list[str]:
        """Role vocabulary the keyword-coverage component compares against.

        Only the job-describing blocks are read, and only their bodies: the
        employer blurb, the heading lines and the masthead (title, company,
        contact) are structure, and a CV can never "cover" them, so counting
        them would depress the coverage ratio for every candidate. The
        masthead is admitted only when the posting has no headings at all and
        it is therefore the whole document. Taxonomy skills are excluded too —
        the skill matcher scores those — except the ones the posting never
        assigned a level to, which deserve exactly this softer treatment.
        """
        body = _joined_content(block for block in blocks if block.is_body and block.heading)
        body = body or _joined_content(block for block in blocks if block.is_body)
        candidates = self._keywords.extract_candidates(
            body or text, language, limit=KEYWORD_CANDIDATE_LIMIT
        )
        terms = [
            candidate.term
            for candidate in candidates
            if not candidate.is_skill and self._is_usable_keyword(candidate.term)
        ]
        extra = sorted(requirement.canonical_name for requirement in unclassified)
        return unique_folded([*terms[:KEYWORD_LIMIT], *extra])[:MAX_DOMAIN_KEYWORDS]

    def _is_usable_keyword(self, term: str) -> bool:
        """Reject redaction placeholders, tokenizer debris and pure structure."""
        words = term.split(" ")
        if any(len(word) < 2 for word in words):
            # "master s degree": the tokenizer's leftover from an apostrophe.
            return False
        if any(word in PLACEHOLDER_TOKENS for word in words):
            return False
        return not all(word in self._marker_stop_words for word in words)


# --------------------------------------------------------- module helpers
def partition_skills(
    drafts: Sequence[SkillRequirement], has_required_block: bool
) -> tuple[list[SkillRequirement], list[SkillRequirement], list[SkillRequirement]]:
    """Split the merged skills into required, preferred and unclassified.

    A skill nobody labelled becomes a hard requirement only when the posting
    has no requirements block at all — then the body *is* the requirement
    list. Otherwise it stays out of both lists and is reported as a keyword.
    """
    required = [draft for draft in drafts if draft.requirement_level is RequirementLevel.REQUIRED]
    preferred = [draft for draft in drafts if draft.requirement_level is RequirementLevel.PREFERRED]
    unclassified = [
        draft for draft in drafts if draft.requirement_level is RequirementLevel.UNSPECIFIED
    ]
    if not has_required_block and unclassified:
        required.extend(
            draft.model_copy(update={"requirement_level": RequirementLevel.REQUIRED})
            for draft in unclassified
        )
        unclassified = []
    return _sorted_requirements(required), _sorted_requirements(preferred), unclassified


def _stronger(first: SkillRequirement, second: SkillRequirement) -> SkillRequirement:
    """Keep the stronger of two readings of the same skill."""
    left = _LEVEL_PRIORITY[first.requirement_level]
    right = _LEVEL_PRIORITY[second.requirement_level]
    if left != right:
        return first if left > right else second
    return first if first.confidence >= second.confidence else second


def _sorted_requirements(values: Iterable[SkillRequirement]) -> list[SkillRequirement]:
    return sorted(values, key=lambda item: (-item.confidence, item.canonical_name))


def _joined_content(blocks: Iterable[Block]) -> str:
    return "\n".join(block.content for block in blocks).strip()
