"""The :class:`JobParser` itself, and the warnings it reports to the caller.

Every step of the reading lives in a module of its own; this one binds those
readers to the extractors they need and assembles their results into a
:class:`ParsedJobDescription`.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.core.config import Settings, get_settings
from app.core.exceptions import EmptyJobDescriptionError
from app.core.logging import get_logger
from app.domain.enums import Language, LanguagePreference, SkillCategory
from app.nlp.keyword_extractor import KeywordExtractor
from app.nlp.language_detector import default_language_detector
from app.nlp.section_detector import HeadingVocabulary, get_heading_vocabulary
from app.nlp.skill_extractor import SkillExtractor
from app.nlp.text_preprocessor import clean_text, content_tokens
from app.parsers.job.blocks import JOB_KEY_REQUIRED, Block, BlockReader, responsibility_bullets
from app.parsers.job.metadata import MetadataReader, language_requirements
from app.parsers.job.requirements import EducationReader, experience_requirement
from app.parsers.job.skills import SkillResolver, partition_skills
from app.privacy.pii_filter import PiiFilter
from app.schemas.job import JobSection, ParsedJobDescription, SkillRequirement

logger = get_logger(__name__)

# ------------------------------------------------------------------- tuning
#: Below this many words a posting cannot state much.
SHORT_JOB_WORDS = 80

# ----------------------------------------------------------------- warnings
NO_HEADING_WARNING = "İlanda bölüm başlıkları tespit edilemedi; tüm metin tek blok olarak işlendi."
NO_REQUIRED_BLOCK_WARNING = (
    "İlanda ayrı bir 'aranan nitelikler' bölümü bulunamadı; beceriler ilanın "
    "genel gövdesinden çıkarıldı."
)
RESPONSIBILITIES_FALLBACK_WARNING = (
    "Sorumluluklar başlığı bulunamadı; görev maddeleri ilanın genel gövdesinden çıkarıldı."
)
NO_RESPONSIBILITIES_WARNING = (
    "İlanda görev maddeleri tespit edilemedi; semantik karşılaştırma sınırlı olacak."
)
NO_SKILLS_WARNING = "İlanda taksonomiyle eşleşen teknik beceri tespit edilemedi."
NO_TITLE_WARNING = "İlan başlığı tespit edilemedi."
LANGUAGE_UNKNOWN_WARNING = "İlan dili güvenilir biçimde tespit edilemedi."
SHORT_JOB_WARNING = "İlan metni kısa; çıkarılan gereksinimler sınırlı olabilir."


def _unclassified_skills_warning(count: int) -> str:
    return (
        f"{count} beceri hangi düzeyde istendiği belirtilmediği için zorunlu ve "
        "tercih listelerine alınmadı; anahtar kelime olarak değerlendirildi."
    )


class JobParser:
    """Reads a job posting into the structured demand side of the match."""

    def __init__(
        self,
        *,
        skill_extractor: SkillExtractor | None = None,
        keyword_extractor: KeywordExtractor | None = None,
        vocabulary: HeadingVocabulary | None = None,
        settings: Settings | None = None,
    ) -> None:
        headings = vocabulary or get_heading_vocabulary()
        self._settings = settings or get_settings()
        self._pii = PiiFilter()
        self._blocks = BlockReader(headings)
        self._metadata = MetadataReader(headings)
        self._skills = SkillResolver(
            skill_extractor or SkillExtractor(),
            keyword_extractor or KeywordExtractor(),
            headings,
        )
        self._education = EducationReader(headings, self._pii)

    # ----------------------------------------------------------- public API
    def parse(
        self,
        raw_text: str,
        *,
        preference: LanguagePreference = LanguagePreference.AUTO,
    ) -> ParsedJobDescription:
        """Turn posting text into the structured requirements of the role.

        Raises :class:`EmptyJobDescriptionError` when the text is too short to
        carry a requirement worth matching against.
        """
        cleaned = clean_text(raw_text)
        if len(cleaned) < self._settings.min_extracted_chars or not content_tokens(cleaned):
            logger.warning(
                "job_below_minimum_length",
                extra={
                    "character_count": len(cleaned),
                    "minimum_characters": self._settings.min_extracted_chars,
                },
            )
            raise EmptyJobDescriptionError()

        text = self._pii.redact(cleaned).text
        detection = default_language_detector.detect(text, preference)
        blocks = self._blocks.split(text)
        has_required_block = any(block.key == JOB_KEY_REQUIRED for block in blocks)
        items = self._blocks.items(blocks)

        drafts = self._skills.drafts(items)
        soft_skills = sorted(
            name for name, draft in drafts.items() if draft.category is SkillCategory.SOFT_SKILLS
        )
        hard = [
            draft for draft in drafts.values() if draft.category is not SkillCategory.SOFT_SKILLS
        ]
        required, preferred, unclassified = partition_skills(hard, has_required_block)

        title = self._metadata.title(text)
        responsibilities, used_fallback = responsibility_bullets(blocks, title)
        domain_keywords = self._skills.domain_keywords(
            blocks, text, detection.language, unclassified
        )
        word_count = len(text.split())

        parsed = ParsedJobDescription(
            language=detection.language,
            language_confidence=detection.confidence,
            title=title,
            seniority=self._metadata.seniority(title, text),
            sections=[
                JobSection(
                    heading=block.heading,
                    content=block.content,
                    requirement_level=block.level,
                )
                for block in blocks
            ],
            required_skills=required,
            preferred_skills=preferred,
            responsibilities=responsibilities,
            soft_skill_expectations=soft_skills,
            domain_keywords=domain_keywords,
            language_requirements=language_requirements(items),
            experience_requirement=experience_requirement(blocks),
            education_requirement=self._education.read(items),
            word_count=word_count,
            parse_warnings=_warnings(
                blocks=blocks,
                title=title,
                required=required,
                preferred=preferred,
                unclassified=unclassified,
                responsibilities=responsibilities,
                used_responsibility_fallback=used_fallback,
                has_required_block=has_required_block,
                language=detection.language,
                word_count=word_count,
            ),
        )
        logger.info(
            "job_parsed",
            extra={
                "language": parsed.language.value,
                "block_count": len(blocks),
                "item_count": len(items),
                "required_skill_count": len(required),
                "preferred_skill_count": len(preferred),
                "unclassified_skill_count": len(unclassified),
                "soft_skill_count": len(soft_skills),
                "responsibility_count": len(responsibilities),
                "keyword_count": len(domain_keywords),
                "word_count": word_count,
                "warning_count": len(parsed.parse_warnings),
            },
        )
        return parsed


# --------------------------------------------------------- module helpers
def _warnings(
    *,
    blocks: Sequence[Block],
    title: str | None,
    required: Sequence[SkillRequirement],
    preferred: Sequence[SkillRequirement],
    unclassified: Sequence[SkillRequirement],
    responsibilities: Sequence[str],
    used_responsibility_fallback: bool,
    has_required_block: bool,
    language: Language,
    word_count: int,
) -> list[str]:
    """Explain, in Turkish, everything the posting did not make explicit."""
    notes: list[str] = []
    if not any(block.heading for block in blocks):
        notes.append(NO_HEADING_WARNING)
    if not has_required_block:
        notes.append(NO_REQUIRED_BLOCK_WARNING)
    if title is None:
        notes.append(NO_TITLE_WARNING)
    if not responsibilities:
        notes.append(NO_RESPONSIBILITIES_WARNING)
    elif used_responsibility_fallback:
        notes.append(RESPONSIBILITIES_FALLBACK_WARNING)
    if not required and not preferred:
        notes.append(NO_SKILLS_WARNING)
    if unclassified:
        notes.append(_unclassified_skills_warning(len(unclassified)))
    if language is Language.UNKNOWN:
        notes.append(LANGUAGE_UNKNOWN_WARNING)
    if word_count < SHORT_JOB_WORDS:
        notes.append(SHORT_JOB_WARNING)
    return notes
