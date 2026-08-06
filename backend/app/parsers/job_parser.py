"""Assembly of a :class:`ParsedJobDescription` from raw posting text.

A posting is read as a list of blocks. Each block inherits a requirement level
from its heading ("Aranan Nitelikler" → required, "Tercih Sebebi" → preferred,
anything else → unspecified) and every bullet inside it may override that
level with a marker of its own. A skill that is only ever mentioned without a
level is *not* silently promoted into the hard requirements: it becomes a
domain keyword unless the posting has no explicit requirements block at all,
in which case the body is all the evidence there is.

Two deliberate decisions are worth stating up front. Personal data is redacted
before anything is extracted, because a posting's contact line would otherwise
leak into ``domain_keywords`` and into every evidence quote. And soft skills
are reported through ``soft_skill_expectations`` only: they are self-declared
and unverifiable in a CV, so counting them as hard requirements would punish
honest candidates in the required-skills sub-score.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import TypeVar

from app.core.config import Settings, get_settings
from app.core.exceptions import EmptyJobDescriptionError
from app.core.logging import get_logger
from app.domain.enums import (
    EducationLevel,
    Language,
    LanguagePreference,
    RequirementLevel,
    SeniorityLevel,
    SkillCategory,
)
from app.nlp.experience_extractor import (
    CompiledMarker,
    aligned_fold,
    best_marker,
    clean_segment,
    compile_markers,
)
from app.nlp.keyword_extractor import KeywordExtractor
from app.nlp.language_detector import default_language_detector
from app.nlp.section_detector import HeadingVocabulary, get_heading_vocabulary
from app.nlp.skill_extractor import SkillExtractor
from app.nlp.text_preprocessor import (
    clean_text,
    content_tokens,
    extract_bullets,
    fold,
    is_bullet_line,
    split_lines,
    split_sentences,
    strip_bullet,
)
from app.privacy.pii_filter import (
    ADDRESS_PLACEHOLDER,
    BIRTH_DATE_PLACEHOLDER,
    DEMOGRAPHIC_PLACEHOLDER,
    EMAIL_PLACEHOLDER,
    IDENTITY_PLACEHOLDER,
    PHONE_PLACEHOLDER,
    URL_PLACEHOLDER,
    PiiFilter,
)
from app.schemas.job import (
    EducationRequirement,
    ExperienceRequirement,
    JobSection,
    ParsedJobDescription,
    SkillRequirement,
)

logger = get_logger(__name__)

__all__ = ["JobParser"]

_MarkerKeyT = TypeVar("_MarkerKeyT")

# --------------------------------------------------------------- block keys
JOB_KEY_RESPONSIBILITIES = "responsibilities"
JOB_KEY_REQUIRED = "required"
JOB_KEY_PREFERRED = "preferred"
#: Blocks that describe the employer rather than the job. Experience,
#: education and language expectations are not read out of them: "üniversite
#: iş birlikleri" in a company blurb is not an education requirement.
NON_BODY_BLOCK_KEYS: frozenset[str] = frozenset({"benefits", "company"})

_LEVEL_BY_BLOCK_KEY: Mapping[str, RequirementLevel] = {
    JOB_KEY_REQUIRED: RequirementLevel.REQUIRED,
    JOB_KEY_PREFERRED: RequirementLevel.PREFERRED,
}
#: Which level survives when one skill is demanded twice.
_LEVEL_PRIORITY: Mapping[RequirementLevel, int] = {
    RequirementLevel.REQUIRED: 2,
    RequirementLevel.PREFERRED: 1,
    RequirementLevel.UNSPECIFIED: 0,
}

# ------------------------------------------------------------------- tuning
#: Requirement markers dropped before compilation. Marker matching tolerates a
#: short inflectional suffix, which turns "artı" into "artık" ("from now on")
#: and would silently downgrade a hard requirement to a nice-to-have. The
#: inflected forms that matter ("artıdır") are separate vocabulary entries.
UNSAFE_REQUIREMENT_MARKERS: frozenset[str] = frozenset({"arti"})
#: Seniority markers trusted inside the title only: with suffix tolerance
#: "mimar"/"architect" also match "mimari"/"architecture" and "uzman" matches
#: "uzmanlık", words every technical posting body contains.
TITLE_ONLY_SENIORITY_MARKERS: frozenset[str] = frozenset({"mimar", "architect", "uzman"})

#: How far into the posting a seniority word still describes the role.
SENIORITY_SEARCH_CHARS = 400
#: Only the opening lines may hold the title.
MAX_TITLE_SCAN_LINES = 5
MIN_TITLE_CHARS = 3
MAX_TITLE_CHARS = 100
MAX_TITLE_WORDS = 12
#: Repeated stripping handles "... (m/f/d) - Remote - Full-time".
MAX_TITLE_TAG_STRIPS = 3

#: Shorter fragments are punctuation, not a requirement item.
MIN_ITEM_CHARS = 3
#: A line at least this long that does not close a sentence was wrapped by a
#: page width, not written as a list item: bullet-less enumerations ("Kod
#: incelemesi yapmak") are far shorter than the width text wraps at. Re-joining
#: those lines is what keeps a skill in the same item as its "zorunludur".
WRAP_MIN_CHARS = 45
MIN_RESPONSIBILITY_CHARS = 8
MAX_RESPONSIBILITIES = 40
#: Candidates requested before the taxonomy skills are filtered out of them.
KEYWORD_CANDIDATE_LIMIT = 40
KEYWORD_LIMIT = 25
MAX_DOMAIN_KEYWORDS = 30
MAX_FIELDS_OF_STUDY = 8
MAX_FIELD_CHARS = 60
MAX_LANGUAGE_REQUIREMENTS = 6
MAX_LANGUAGE_LEVELS = 3
#: Longest evidence quote kept on a requirement.
EVIDENCE_MAX_CHARS = 200
#: Below this many words a posting cannot state much.
SHORT_JOB_WORDS = 80
#: Upper bound of a believable years-of-experience demand (schema allows 50).
MAX_REQUIRED_YEARS = 50.0

#: Confidence per years-of-experience pattern, strongest wording first.
EXPERIENCE_EXPLICIT_MINIMUM_CONFIDENCE = 0.95
EXPERIENCE_RANGE_CONFIDENCE = 0.9
EXPERIENCE_OPEN_ENDED_CONFIDENCE = 0.85
EXPERIENCE_IMPLIED_CONFIDENCE = 0.8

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

#: Confidence of an education demand, by how explicitly it was stated.
EDUCATION_REQUIRED_CONFIDENCE = 0.9
EDUCATION_UNSPECIFIED_CONFIDENCE = 0.65
EDUCATION_PREFERRED_ONLY_CONFIDENCE = 0.6
EDUCATION_FIELD_ONLY_CONFIDENCE = 0.5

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


# ------------------------------------------------------------------ regexes
_WHITESPACE_RE = re.compile(r"\s+")
#: Punctuation that closes a sentence, so the next line starts a new thought.
_SENTENCE_END_CHARS = (".", "!", "?", ":", ";", "…")
#: A leading article on a captured field name ("a quantitative field").
_FIELD_ARTICLE_RE = re.compile(r"^(?:an?|the|bir)\s+", re.IGNORECASE)
#: "(m/f/d)", "(m/w/d)", "(k/e)" — a gender notation, never part of the role.
GENDER_NOTATION_RE = re.compile(r"\s*\((?:[mfdwkehxgn](?:\s*/\s*[mfdwkehxgn]){1,3})\)")
#: A trailing work-mode or employment tag. Seniority words are not listed here
#: on purpose: "Intern"/"Stajyer" belong to the role and must survive.
TITLE_TAG_RE = re.compile(
    r"\s*(?:[-–—|/]|\()\s*"
    r"(?:remote|hybrid|on[\s-]?site|onsite|uzaktan|hibrit|ofisten"
    r"|full[\s-]?time|part[\s-]?time|tam zamanli|yari zamanli)"
    r"\s*\)?\s*$"
)

_YEAR_UNIT = r"(?:yil\w*|sene\w*|years?|yrs?)"
_MINIMUM_LABEL = r"(?:en az(?:indan)?|asgari|minimum|min\.|at least|over|more than|no less than)"
#: "en az 3 yıl" / "minimum 3 years".
EXPERIENCE_MINIMUM_RE = re.compile(rf"{_MINIMUM_LABEL}\s*(?P<min>\d{{1,2}})\s*\+?\s*{_YEAR_UNIT}")
#: "3-5 yıl" / "3 to 5 years" / "2 ile 4 yıl".
EXPERIENCE_RANGE_RE = re.compile(
    rf"(?<!\d)(?P<min>\d{{1,2}})\s*(?:-|–|—|to|ile|ila)\s*(?P<max>\d{{1,2}})\s*\+?\s*{_YEAR_UNIT}"
)
#: "3 yıl ve üzeri".
EXPERIENCE_OVER_RE = re.compile(
    rf"(?<!\d)(?P<min>\d{{1,2}})\s*{_YEAR_UNIT}\s*(?:ve\s+)?(?:uzeri|uzerinde|ustu|ve ustu)"
)
#: "5+ yıl".
EXPERIENCE_PLUS_RE = re.compile(rf"(?<!\d)(?P<min>\d{{1,2}})\s*\+\s*{_YEAR_UNIT}")
#: "3 yıl yazılım geliştirme deneyimi" / "3 years of experience".
EXPERIENCE_IMPLIED_RE = re.compile(
    rf"(?<!\d)(?P<min>\d{{1,2}})\s*{_YEAR_UNIT}(?:\s+[\w.+#/-]+){{0,3}}?"
    r"\s*(?:deneyim\w*|tecrube\w*|experience)"
)
_EXPERIENCE_PATTERNS: tuple[tuple[re.Pattern[str], float], ...] = (
    (EXPERIENCE_MINIMUM_RE, EXPERIENCE_EXPLICIT_MINIMUM_CONFIDENCE),
    (EXPERIENCE_RANGE_RE, EXPERIENCE_RANGE_CONFIDENCE),
    (EXPERIENCE_OVER_RE, EXPERIENCE_RANGE_CONFIDENCE),
    (EXPERIENCE_PLUS_RE, EXPERIENCE_OPEN_ENDED_CONFIDENCE),
    (EXPERIENCE_IMPLIED_RE, EXPERIENCE_IMPLIED_CONFIDENCE),
)

STUDENT_RE = re.compile(
    r"(?<!\w)(?:ogrenci\w*|devam eden|okumakta|son sinif|student\w*"
    r"|currently enrolled|still enrolled)(?!\w)"
)
NEW_GRADUATE_RE = re.compile(
    r"(?<!\w)(?:yeni mezun\w*|new grad|new graduates?|entry[\s-]level)(?!\w)"
)
RELATED_FIELD_RE = re.compile(
    r"(?<!\w)(?:ilgili (?:bolum|muhendislik|alan|dal)\w{0,8}"
    r"|benzer (?:bolum|alan)\w{0,8}"
    r"|related (?:field|discipline|area|department)s?"
    r"|similar fields?|quantitative fields?)(?!\w)"
)
RELATED_FIELD_LABEL = "İlgili bölümler"

#: Study fields recognised by name. Only the vocabulary is static: an entry
#: reaches the output solely because the posting names it.
FIELD_NAMES: tuple[str, ...] = (
    "Bilgisayar Mühendisliği",
    "Yazılım Mühendisliği",
    "Bilgisayar Bilimleri",
    "Elektrik-Elektronik Mühendisliği",
    "Elektronik Mühendisliği",
    "Endüstri Mühendisliği",
    "Matematik Mühendisliği",
    "Yönetim Bilişim Sistemleri",
    "Bilişim Sistemleri Mühendisliği",
    "İstatistik",
    "Matematik",
    "Fizik",
    "Veri Bilimi",
    "Computer Engineering",
    "Computer Science",
    "Software Engineering",
    "Electrical Engineering",
    "Electronics Engineering",
    "Industrial Engineering",
    "Information Systems",
    "Data Science",
    "Statistics",
    "Mathematics",
    "Physics",
)
#: Generic nouns a field name may not consist of on its own.
_FIELD_NOISE: frozenset[str] = frozenset(
    {
        "muhendisligi",
        "muhendislik",
        "bolumu",
        "bolum",
        "ilgili",
        "benzer",
        "related",
        "similar",
        "engineering",
        "department",
    }
)
#: Coordinating words that end a captured field name.
_FIELD_STOP_SEQUENCES: tuple[str, ...] = (" veya ", " ya da ", " ve ", " or ", " and ")

#: "Bilgisayar Mühendisliği" style names, including ones outside the vocabulary.
TR_ENGINEERING_FIELD_RE = re.compile(r"(?<!\w)(?:[a-z0-9]+[\s-]){0,2}muhendisligi(?!\w)")
#: "Bilgisayar Bilimleri bölümünden mezun".
TR_DEPARTMENT_FIELD_RE = re.compile(r"(?<!\w)(?P<field>(?:[a-z0-9]+\s){1,3})bolum\w{0,8}(?!\w)")
#: "degree in Computer Science", "Department of Statistics".
EN_FIELD_RE = re.compile(
    r"(?<!\w)(?:department of|degree in|bachelor(?:'s)?(?:\s+degree)?\s+in"
    r"|master(?:'s)?(?:\s+degree)?\s+in|b\.?sc\.?\s+in|m\.?sc\.?\s+in"
    r"|major(?:ing)?\s+in|graduated?\s+in|studies\s+in)\s+"
    r"(?P<field>[a-z0-9][^,;.|\n]{2,60})"
)

LANGUAGE_NAMES: tuple[str, ...] = (
    "İngilizce",
    "English",
    "Almanca",
    "German",
    "Fransızca",
    "French",
    "İspanyolca",
    "Spanish",
    "İtalyanca",
    "Italian",
    "Arapça",
    "Arabic",
    "Rusça",
    "Russian",
    "Çince",
    "Chinese",
    "Japonca",
    "Japanese",
    "Türkçe",
    "Turkish",
)
PROFICIENCY_TERMS: tuple[str, ...] = (
    "Akıcı",
    "İleri seviye",
    "İleri düzey",
    "Çok iyi derecede",
    "İyi derecede",
    "Orta seviye",
    "Ana dil",
    "Advanced",
    "Fluent",
    "Native",
    "Upper intermediate",
    "Intermediate",
    "Business level",
    "Professional working proficiency",
)
CEFR_RE = re.compile(r"(?<!\w)([abc][12])(?!\w)")
CEFR_CODES: frozenset[str] = frozenset({"A1", "A2", "B1", "B2", "C1", "C2"})


def _lookup(values: Sequence[str]) -> dict[str, str]:
    """Index display terms by their folded form."""
    return {fold(value): value for value in values}


def _alternation_pattern(keys: Iterable[str]) -> re.Pattern[str]:
    """One whole-word alternation over folded keys, longest match first."""
    ordered = sorted({key for key in keys if key}, key=lambda item: (-len(item), item))
    return re.compile(rf"(?<!\w)(?:{'|'.join(re.escape(key) for key in ordered)})(?!\w)")


_FIELD_LOOKUP = _lookup(FIELD_NAMES)
FIELD_VOCABULARY_RE = _alternation_pattern(_FIELD_LOOKUP)
_LANGUAGE_LOOKUP = _lookup(LANGUAGE_NAMES)
LANGUAGE_NAME_RE = _alternation_pattern(_LANGUAGE_LOOKUP)
_PROFICIENCY_LOOKUP = _lookup(PROFICIENCY_TERMS)
PROFICIENCY_RE = _alternation_pattern(_PROFICIENCY_LOOKUP)


# ------------------------------------------------------------ value objects
@dataclass(frozen=True, slots=True)
class _Block:
    """One heading-delimited region of the posting."""

    key: str | None
    heading: str | None
    content: str
    level: RequirementLevel

    @property
    def is_body(self) -> bool:
        """False for the blocks that describe the employer, not the job."""
        return self.key not in NON_BODY_BLOCK_KEYS


@dataclass(frozen=True, slots=True)
class _Item:
    """A single bullet or sentence together with the level that applies to it."""

    text: str
    level: RequirementLevel
    is_body: bool


@dataclass(frozen=True, slots=True)
class _YearsCandidate:
    """One years-of-experience reading, ranked against the other readings."""

    min_years: float
    max_years: float | None
    raw_text: str
    confidence: float
    offset: int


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
        self._skills = skill_extractor or SkillExtractor()
        self._keywords = keyword_extractor or KeywordExtractor()
        self._vocabulary = vocabulary or get_heading_vocabulary()
        self._settings = settings or get_settings()
        self._pii = PiiFilter()

        markers = self._vocabulary.requirement_markers
        self._required_markers = compile_markers(
            {RequirementLevel.REQUIRED: _safe_markers(markers.get(RequirementLevel.REQUIRED, ()))}
        )
        self._preferred_markers = compile_markers(
            {RequirementLevel.PREFERRED: _safe_markers(markers.get(RequirementLevel.PREFERRED, ()))}
        )
        self._education_markers = compile_markers(self._vocabulary.education_markers)
        self._marker_stop_words = _marker_words(
            (
                *markers.get(RequirementLevel.REQUIRED, ()),
                *markers.get(RequirementLevel.PREFERRED, ()),
                *(
                    value
                    for values in self._vocabulary.education_markers.values()
                    for value in values
                ),
            )
        )
        self._title_seniority_markers = compile_markers(self._vocabulary.seniority_markers)
        self._body_seniority_markers = compile_markers(
            {
                level: tuple(value for value in values if value not in TITLE_ONLY_SENIORITY_MARKERS)
                for level, values in self._vocabulary.seniority_markers.items()
            }
        )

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
        blocks = self._split_blocks(text)
        has_required_block = any(block.key == JOB_KEY_REQUIRED for block in blocks)
        items = self._items(blocks)

        drafts = self._skill_drafts(items)
        soft_skills = sorted(
            name for name, draft in drafts.items() if draft.category is SkillCategory.SOFT_SKILLS
        )
        hard = [
            draft for draft in drafts.values() if draft.category is not SkillCategory.SOFT_SKILLS
        ]
        required, preferred, unclassified = _partition(hard, has_required_block)

        title = self._title(text)
        responsibilities, used_fallback = self._responsibilities(blocks, title)
        domain_keywords = self._domain_keywords(blocks, text, detection.language, unclassified)
        word_count = len(text.split())

        parsed = ParsedJobDescription(
            language=detection.language,
            language_confidence=detection.confidence,
            title=title,
            seniority=self._seniority(title, text),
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
            language_requirements=self._language_requirements(items),
            experience_requirement=self._experience_requirement(blocks),
            education_requirement=self._education_requirement(items),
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

    # --------------------------------------------------------------- blocks
    def _split_blocks(self, text: str) -> list[_Block]:
        """Cut the posting at every recognised block heading."""
        lines = text.splitlines()
        boundaries: list[tuple[int, str, str, str]] = []
        for index, line in enumerate(lines):
            if not line.strip():
                continue
            match = self._vocabulary.match_job_heading_line(line)
            if match is not None:
                boundaries.append((index, match.section_key, match.heading, match.inline_content))

        blocks: list[_Block] = []
        first = boundaries[0][0] if boundaries else len(lines)
        preamble = "\n".join(lines[:first]).strip()
        if preamble:
            blocks.append(
                _Block(
                    key=None,
                    heading=None,
                    content=preamble,
                    level=RequirementLevel.UNSPECIFIED,
                )
            )

        for position, (index, key, heading, inline) in enumerate(boundaries):
            end = boundaries[position + 1][0] if position + 1 < len(boundaries) else len(lines)
            body = lines[index + 1 : end]
            parts = [inline, *body] if inline else body
            blocks.append(
                _Block(
                    key=key,
                    heading=heading,
                    content="\n".join(parts).strip(),
                    level=_LEVEL_BY_BLOCK_KEY.get(key, RequirementLevel.UNSPECIFIED),
                )
            )
        return blocks

    def _items(self, blocks: Sequence[_Block]) -> list[_Item]:
        """Flatten the blocks into level-annotated bullets."""
        items: list[_Item] = []
        for block in blocks:
            for text in _split_items(block.content):
                items.append(
                    _Item(
                        text=text,
                        level=self._item_level(text, block.level),
                        is_body=block.is_body,
                    )
                )
        return items

    def _item_level(self, text: str, block_level: RequirementLevel) -> RequirementLevel:
        """Let a bullet's own wording override the level of its block.

        A "tercihen" inside a requirements block downgrades that one bullet,
        and it wins over a competing "zorunlu" in an unlabelled block: calling
        a nice-to-have mandatory is the more damaging of the two mistakes.
        """
        folded = fold(text)
        if best_marker(self._preferred_markers, folded) is not None:
            return RequirementLevel.PREFERRED
        if (
            block_level is RequirementLevel.UNSPECIFIED
            and best_marker(self._required_markers, folded) is not None
        ):
            return RequirementLevel.REQUIRED
        return block_level

    # --------------------------------------------------------------- skills
    def _skill_drafts(self, items: Sequence[_Item]) -> dict[str, SkillRequirement]:
        """Collect one requirement per canonical skill, strongest level wins."""
        merged: dict[str, SkillRequirement] = {}
        for item in items:
            for requirement in self._skills.find_requirements(item.text, item.level):
                current = merged.get(requirement.canonical_name)
                merged[requirement.canonical_name] = (
                    requirement if current is None else _stronger(current, requirement)
                )
        return merged

    def _domain_keywords(
        self,
        blocks: Sequence[_Block],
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
        return _unique_folded([*terms[:KEYWORD_LIMIT], *extra])[:MAX_DOMAIN_KEYWORDS]

    def _is_usable_keyword(self, term: str) -> bool:
        """Reject redaction placeholders, tokenizer debris and pure structure."""
        words = term.split(" ")
        if any(len(word) < 2 for word in words):
            # "master s degree": the tokenizer's leftover from an apostrophe.
            return False
        if any(word in PLACEHOLDER_TOKENS for word in words):
            return False
        return not all(word in self._marker_stop_words for word in words)

    # ---------------------------------------------------------------- title
    def _title(self, text: str) -> str | None:
        """The role name, taken from the first line that reads like one."""
        for line in split_lines(text)[:MAX_TITLE_SCAN_LINES]:
            if self._vocabulary.match_job_heading_line(line) is not None:
                continue
            candidate = _clean_title(line)
            if candidate is not None:
                return candidate
        return None

    def _seniority(self, title: str | None, text: str) -> SeniorityLevel:
        """Seniority from the title, falling back to the opening paragraphs."""
        if title:
            found = best_marker(self._title_seniority_markers, fold(title))
            if found is not None:
                return found[0]
        head = fold(text[:SENIORITY_SEARCH_CHARS])
        found = best_marker(self._body_seniority_markers, head)
        return found[0] if found is not None else SeniorityLevel.UNKNOWN

    # ----------------------------------------------------- responsibilities
    def _responsibilities(
        self, blocks: Sequence[_Block], title: str | None
    ) -> tuple[list[str], bool]:
        """Duty bullets, with a documented fallback for heading-less postings.

        Three of the four semantic comparisons are made against these bullets,
        so a posting that simply never writes "Sorumluluklar" must not lose
        them; the general body is used instead and the caller is told.
        """
        bullets: list[str] = []
        for block in blocks:
            if block.key == JOB_KEY_RESPONSIBILITIES:
                bullets.extend(extract_bullets(_unwrap(block.content)))

        used_fallback = False
        if not bullets:
            used_fallback = True
            for block in blocks:
                if block.key is not None:
                    continue
                bullets.extend(extract_bullets(_unwrap(_drop_title_line(block.content, title))))

        cleaned = _unique_folded(
            bullet for bullet in bullets if len(bullet.strip()) >= MIN_RESPONSIBILITY_CHARS
        )
        return cleaned[:MAX_RESPONSIBILITIES], used_fallback

    # ----------------------------------------------------------- experience
    def _experience_requirement(self, blocks: Sequence[_Block]) -> ExperienceRequirement:
        """Years-of-experience demand, read from the job-describing blocks."""
        text = "\n".join(block.content for block in blocks if block.is_body)
        source, folded = aligned_fold(text)
        candidates: list[_YearsCandidate] = []
        for pattern, confidence in _EXPERIENCE_PATTERNS:
            for match in pattern.finditer(folded):
                candidate = _years_candidate(source, match, confidence)
                if candidate is not None:
                    candidates.append(candidate)
        if not candidates:
            return ExperienceRequirement()

        best = min(candidates, key=lambda item: (-item.confidence, item.offset))
        return ExperienceRequirement(
            min_years=best.min_years,
            max_years=best.max_years,
            raw_text=best.raw_text,
            confidence=best.confidence,
            is_specified=True,
        )

    # ------------------------------------------------------------ education
    def _education_requirement(self, items: Sequence[_Item]) -> EducationRequirement:
        """Degree, field and student/new-graduate acceptance of the posting."""
        required: list[EducationLevel] = []
        unspecified: list[EducationLevel] = []
        preferred: list[EducationLevel] = []
        fields: list[str] = []
        evidence: str | None = None
        accepts_students = False
        accepts_new_graduates = False

        for item in items:
            if not item.is_body:
                continue
            source, folded = aligned_fold(item.text)
            accepts_students = accepts_students or STUDENT_RE.search(folded) is not None
            accepts_new_graduates = (
                accepts_new_graduates or NEW_GRADUATE_RE.search(folded) is not None
            )
            item_fields = _fields_of_study(source, folded)
            fields.extend(item_fields)
            levels = _matched_keys(self._education_markers, folded)
            if not levels and not item_fields:
                continue
            if evidence is None:
                evidence = self._pii.redact_excerpt(item.text, max_chars=EVIDENCE_MAX_CHARS)
            if item.level is RequirementLevel.PREFERRED:
                preferred.extend(levels)
            elif item.level is RequirementLevel.REQUIRED:
                required.extend(levels)
            else:
                unspecified.extend(levels)

        demanded = required or unspecified
        minimum = min(demanded, key=_level_rank) if demanded else EducationLevel.UNKNOWN
        preferred_level = max(preferred, key=_level_rank) if preferred else EducationLevel.UNKNOWN
        if preferred_level is not EducationLevel.UNKNOWN and (
            minimum is not EducationLevel.UNKNOWN and preferred_level.rank <= minimum.rank
        ):
            # A "preferred" degree that is not above the minimum adds nothing.
            preferred_level = EducationLevel.UNKNOWN

        unique_fields = _unique_folded(fields)[:MAX_FIELDS_OF_STUDY]
        is_specified = bool(
            demanded or preferred_level is not EducationLevel.UNKNOWN or unique_fields
        )
        return EducationRequirement(
            minimum_level=minimum,
            preferred_level=preferred_level,
            fields_of_study=unique_fields,
            accepts_students=accepts_students,
            accepts_new_graduates=accepts_new_graduates,
            raw_text=evidence if is_specified else None,
            confidence=_education_confidence(
                required=required,
                unspecified=unspecified,
                preferred=preferred,
                fields=unique_fields,
            ),
            is_specified=is_specified,
        )

    # ------------------------------------------------------------ languages
    def _language_requirements(self, items: Sequence[_Item]) -> list[str]:
        """Spoken-language expectations, each with the level stated beside it."""
        entries: list[str] = []
        for item in items:
            if not item.is_body:
                continue
            folded = fold(item.text)
            levels = _language_levels(folded)
            names = _unique_folded(
                _LANGUAGE_LOOKUP[match.group(0)] for match in LANGUAGE_NAME_RE.finditer(folded)
            )
            if names:
                entries.extend(_format_language(name, levels) for name in names)
            else:
                # A CEFR code stands on its own; "ileri düzey" does not — in
                # "ileri düzey Python bilgisi" it qualifies a technology.
                entries.extend(level for level in levels if level in CEFR_CODES)
        return _unique_folded(entries)[:MAX_LANGUAGE_REQUIREMENTS]


# --------------------------------------------------------- module helpers
def _safe_markers(values: Sequence[str]) -> tuple[str, ...]:
    """Drop the markers whose suffix-tolerant form matches unrelated words."""
    return tuple(value for value in values if value not in UNSAFE_REQUIREMENT_MARKERS)


def _joined_content(blocks: Iterable[_Block]) -> str:
    return "\n".join(block.content for block in blocks).strip()


def _marker_words(markers: Iterable[str]) -> frozenset[str]:
    """The individual folded words of the markers that announce structure.

    A candidate keyword built solely out of these ("tercih sebebi",
    "bachelor") describes how the posting is organised, not what the role is
    about, so it is not published as domain vocabulary.
    """
    return frozenset(word for marker in markers for word in fold(marker).split() if word)


def _matched_keys(markers: Sequence[CompiledMarker[_MarkerKeyT]], folded: str) -> list[_MarkerKeyT]:
    """Every marker key present in ``folded``, longest form winning an overlap.

    Claiming spans is what keeps "yüksek lisans" from also counting as
    "lisans", and "lisans" from also counting as "lise".
    """
    claimed: list[tuple[int, int]] = []
    keys: list[_MarkerKeyT] = []
    for marker in markers:
        for match in marker.pattern.finditer(folded):
            start, end = match.span()
            if any(start < other_end and other_start < end for other_start, other_end in claimed):
                continue
            claimed.append((start, end))
            keys.append(marker.key)
    return keys


def _unwrap(content: str) -> str:
    """Re-join the lines a fixed page width cut in the middle of a sentence.

    A continuation is appended to a line only when that line is wide enough to
    have been wrapped and does not end a sentence, and when the continuation is
    not itself a bullet — so a real list, bulleted or not, is left intact.
    """
    joined: list[str] = []
    for raw_line in content.split("\n"):
        line = raw_line.strip()
        previous = joined[-1] if joined else ""
        if (
            line
            and not is_bullet_line(line)
            and len(previous) >= WRAP_MIN_CHARS
            and not previous.endswith(_SENTENCE_END_CHARS)
        ):
            joined[-1] = f"{previous} {line}"
            continue
        joined.append(line)
    return "\n".join(joined)


def _split_items(content: str) -> list[str]:
    """Split a block into the smallest units a requirement level applies to."""
    items: list[str] = []
    for line in split_lines(_unwrap(content)):
        stripped = strip_bullet(line)
        if not stripped:
            continue
        for part in split_sentences(stripped) or [stripped]:
            if len(part) >= MIN_ITEM_CHARS:
                items.append(part)
    return items


def _stronger(first: SkillRequirement, second: SkillRequirement) -> SkillRequirement:
    """Keep the stronger of two readings of the same skill."""
    left = _LEVEL_PRIORITY[first.requirement_level]
    right = _LEVEL_PRIORITY[second.requirement_level]
    if left != right:
        return first if left > right else second
    return first if first.confidence >= second.confidence else second


def _partition(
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


def _sorted_requirements(values: Iterable[SkillRequirement]) -> list[SkillRequirement]:
    return sorted(values, key=lambda item: (-item.confidence, item.canonical_name))


def _clean_title(line: str) -> str | None:
    """Strip the decoration a posting hangs off its role name."""
    if not line.strip():
        return None
    text = _remove_matches(line, GENDER_NOTATION_RE)
    for _ in range(MAX_TITLE_TAG_STRIPS):
        stripped = _remove_matches(text, TITLE_TAG_RE)
        if stripped == text:
            break
        text = stripped
    candidate = clean_segment(_WHITESPACE_RE.sub(" ", text))
    if not MIN_TITLE_CHARS <= len(candidate) <= MAX_TITLE_CHARS:
        return None
    if len(candidate.split()) > MAX_TITLE_WORDS:
        return None
    return candidate if any(char.isalpha() for char in candidate) else None


def _remove_matches(text: str, pattern: re.Pattern[str]) -> str:
    """Delete every occurrence of a folded-ASCII ``pattern`` from ``text``."""
    source, folded = aligned_fold(text)
    spans = [match.span() for match in pattern.finditer(folded)]
    if not spans:
        return source
    parts: list[str] = []
    cursor = 0
    for start, end in spans:
        parts.append(source[cursor:start])
        cursor = end
    parts.append(source[cursor:])
    return "".join(parts)


def _drop_title_line(content: str, title: str | None) -> str:
    """Remove the leading title line so it cannot pose as a responsibility."""
    if title is None:
        return content
    lines = content.split("\n")
    needle = fold(title)
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        if needle in fold(line):
            return "\n".join([*lines[:index], *lines[index + 1 :]])
        break
    return content


def _years_candidate(
    source: str, match: re.Match[str], confidence: float
) -> _YearsCandidate | None:
    """Turn one regex hit into a comparable years-of-experience reading."""
    minimum = _years_value(match, "min")
    if minimum is None:
        return None
    maximum = _years_value(match, "max")
    if maximum is not None and maximum < minimum:
        return None
    return _YearsCandidate(
        min_years=minimum,
        max_years=maximum,
        raw_text=source[match.start() : match.end()].strip(),
        confidence=confidence,
        offset=match.start(),
    )


def _years_value(match: re.Match[str], group: str) -> float | None:
    """Read a numeric group, rejecting values no posting could mean."""
    raw = match.groupdict().get(group)
    if raw is None:
        return None
    value = float(raw)
    return value if 0.0 <= value <= MAX_REQUIRED_YEARS else None


def _level_rank(level: EducationLevel) -> int:
    return level.rank


def _education_confidence(
    *,
    required: Sequence[EducationLevel],
    unspecified: Sequence[EducationLevel],
    preferred: Sequence[EducationLevel],
    fields: Sequence[str],
) -> float:
    """How firmly the posting stated its education expectation."""
    if required:
        return EDUCATION_REQUIRED_CONFIDENCE
    if unspecified:
        return EDUCATION_UNSPECIFIED_CONFIDENCE
    if preferred:
        return EDUCATION_PREFERRED_ONLY_CONFIDENCE
    return EDUCATION_FIELD_ONLY_CONFIDENCE if fields else 0.0


def _fields_of_study(source: str, folded: str) -> list[str]:
    """Programme names one item mentions, in the order they appear."""
    found: list[tuple[int, str]] = []
    for match in FIELD_VOCABULARY_RE.finditer(folded):
        found.append((match.start(), _FIELD_LOOKUP[match.group(0)]))
    for match in TR_ENGINEERING_FIELD_RE.finditer(folded):
        found.append((match.start(), source[match.start() : match.end()]))
    for pattern in (TR_DEPARTMENT_FIELD_RE, EN_FIELD_RE):
        for match in pattern.finditer(folded):
            start, end = match.span("field")
            found.append((start, source[start:end]))
    if RELATED_FIELD_RE.search(folded) is not None:
        found.append((len(source), RELATED_FIELD_LABEL))

    found.sort(key=lambda item: item[0])
    fields: list[str] = []
    for _, raw in found:
        value = _trim_field(raw)
        if value is not None:
            fields.append(value)
    return fields


def _trim_field(value: str) -> str | None:
    """Cut a captured field at the first coordination and validate it."""
    candidate = value
    for stop in _FIELD_STOP_SEQUENCES:
        index = fold(candidate).find(stop)
        if index > 0:
            candidate = candidate[:index]
    candidate = clean_segment(_FIELD_ARTICLE_RE.sub("", clean_segment(candidate)))
    if not candidate or len(candidate) > MAX_FIELD_CHARS:
        return None
    if not any(char.isalpha() for char in candidate):
        return None
    return None if fold(candidate) in _FIELD_NOISE else candidate


def _language_levels(folded: str) -> list[str]:
    """CEFR codes and proficiency wording found in one item, in order."""
    found: list[tuple[int, str]] = [
        (match.start(), match.group(1).upper()) for match in CEFR_RE.finditer(folded)
    ]
    found.extend(
        (match.start(), _PROFICIENCY_LOOKUP[match.group(0)])
        for match in PROFICIENCY_RE.finditer(folded)
    )
    found.sort(key=lambda item: item[0])
    return _unique_folded(value for _, value in found)[:MAX_LANGUAGE_LEVELS]


def _format_language(name: str, levels: Sequence[str]) -> str:
    return f"{name} ({', '.join(levels)})" if levels else name


def _unique_folded(values: Iterable[str]) -> list[str]:
    """Deduplicate on the folded form, keeping the first spelling seen."""
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = value.strip()
        key = fold(text)
        if not text or key in seen:
            continue
        seen.add(key)
        result.append(text)
    return result


def _warnings(
    *,
    blocks: Sequence[_Block],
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
