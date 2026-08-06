"""Assembly of a :class:`ParsedCV` from already extracted document text.

This is the stage where every extractor is combined, and it is deliberately
the most defensive one in the pipeline. A CV whose layout defeats the section
detector still produces a usable profile: the skill and keyword stages read
whatever single block the detector hands back, the date-driven extractors
report nothing rather than inventing entries, and the reason for every gap is
recorded in ``parse_warnings`` (Turkish, ready to show) so that the report can
explain a degradation instead of silently scoring the candidate down.

Personal data is removed *before* anything else sees the text, so no later
stage — evidence quotes, keywords, embeddings, logs — can ever read a name, an
address or a phone number.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import date

from app.core.config import Settings, get_settings
from app.core.exceptions import EmptyCvError
from app.core.logging import get_logger
from app.domain.enums import (
    CVSectionType,
    EvidenceKind,
    Language,
    LanguagePreference,
    SkillCategory,
)
from app.nlp.education_extractor import EducationExtractor
from app.nlp.experience_extractor import (
    DateRangeParser,
    ExperienceExtractor,
    ParsedPeriod,
    clean_segment,
    split_entry_blocks,
    utc_today,
)
from app.nlp.keyword_extractor import KeywordExtractor
from app.nlp.language_detector import default_language_detector
from app.nlp.section_detector import SectionDetector
from app.nlp.skill_extractor import SkillExtractor
from app.nlp.taxonomy import SkillTaxonomy, get_taxonomy
from app.nlp.text_preprocessor import (
    clean_text,
    content_tokens,
    fold,
    has_quantified_outcome,
    is_bullet_line,
    join_non_empty,
    split_lines,
    strip_bullet,
)
from app.parsers.text_extractor import ExtractedText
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
from app.schemas.cv import (
    CertificationEntry,
    CVSection,
    DateRange,
    EducationEntry,
    ExperienceEntry,
    ExperienceSummary,
    ParsedCV,
    ProjectEntry,
    Skill,
)

logger = get_logger(__name__)

__all__ = ["PLACEHOLDER_TOKENS", "CVParser"]

# ------------------------------------------------------------------- tuning
#: Keywords kept, and how many are requested before placeholders are filtered.
KEYWORD_LIMIT = 25
KEYWORD_FETCH_LIMIT = 40
#: Below this many words a CV cannot support high-confidence components.
SHORT_CV_WORDS = 120

#: Upper bounds that stop a pathological document producing endless lists.
MAX_PROJECTS = 20
MAX_PROJECT_TECHNOLOGIES = 15
MAX_EXPERIENCE_TECHNOLOGIES = 15
MAX_CERTIFICATIONS = 25
MAX_SPOKEN_LANGUAGES = 12

#: Project block shaping.
MIN_PROJECT_BLOCK_CHARS = 6
MAX_PROJECT_NAME_CHARS = 90
MAX_PROJECT_NAME_WORDS = 10
#: A description this long is a real explanation rather than a stray fragment.
MIN_PROJECT_DESCRIPTION_CHARS = 25

#: Certification line shaping. The year bounds mirror ``CertificationEntry``.
MIN_CERTIFICATION_CHARS = 4
MAX_CERTIFICATION_LINE_CHARS = 160
MIN_CERTIFICATION_YEAR = 1950
MAX_CERTIFICATION_YEAR = 2100

MAX_SPOKEN_LANGUAGE_CHARS = 60

#: Confidence budget of a project entry, spent on what could actually be read.
PROJECT_BASE_CONFIDENCE = 0.4
PROJECT_NAME_BONUS = 0.2
PROJECT_DESCRIPTION_BONUS = 0.2
PROJECT_TECHNOLOGY_BONUS = 0.15
PROJECT_PERIOD_BONUS = 0.05

#: Tokens the PII filter leaves behind. They are placeholders, not content, so
#: a document that consists solely of them has nothing left to analyse.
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

# ----------------------------------------------------------------- warnings
NO_SECTION_WARNING = "Bölüm başlıkları tespit edilemedi; tüm belge tek blok olarak işlendi."
NO_SUMMARY_WARNING = "Özet/hakkımda bölümü bulunamadı; semantik karşılaştırma sınırlı olacak."
NO_SKILLS_WARNING = "CV'de taksonomiyle eşleşen teknik yetkinlik bulunamadı."
NO_EXPERIENCE_SECTION_WARNING = "İş deneyimi bölümü tespit edilemedi; deneyim süresi hesaplanamadı."
UNREADABLE_EXPERIENCE_WARNING = (
    "Deneyim bölümü bulundu ancak içinden ayrıştırılabilir bir kayıt çıkarılamadı."
)
UNDETERMINED_EXPERIENCE_WARNING = (
    "Deneyim tarihleri okunamadı; toplam deneyim süresi belirlenemedi."
)
NO_EDUCATION_WARNING = "Eğitim bilgisi tespit edilemedi."
NO_PROJECTS_WARNING = "Proje bölümü bulunamadı; proje uygunluğu değerlendirilemeyecek."
LANGUAGE_UNKNOWN_WARNING = "Belgenin dili güvenilir biçimde tespit edilemedi."
SHORT_CV_WARNING = "CV içeriği kısa; bazı bileşenler düşük güvenle hesaplanacak."

# ------------------------------------------------------------------ regexes
#: A four digit year standing on its own.
_YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
#: Separators that split ``"Proje Adı — açıklama"`` into a label and a body.
_LABEL_SPLIT_RE = re.compile(r"\s+[–—]\s+|\s+-\s+|\s*\|\s*|\s*:\s+")
#: Certification lines are never split on a comma: ``"AWS Developer,
#: Associate"`` is one certificate name, not a name and an issuer.
_CERTIFICATION_SPLIT_RE = re.compile(r"\s*\|\s*|\s+[–—]\s+|\s+-\s+")
_LANGUAGE_ITEM_SPLIT_RE = re.compile(r"\s*[,;]\s*|\s*\|\s*")
#: Strips ``"(C1)"``/``": ileri"`` off a language entry to expose its bare name.
_LANGUAGE_LEVEL_SPLIT_RE = re.compile(r"[(:–—]|\s-\s")


class CVParser:
    """Builds the structured CV profile every matching component reads.

    The collaborators are injectable so that a test can drive one stage with a
    stub without having to construct the whole NLP stack.
    """

    def __init__(
        self,
        *,
        section_detector: SectionDetector | None = None,
        skill_extractor: SkillExtractor | None = None,
        experience_extractor: ExperienceExtractor | None = None,
        education_extractor: EducationExtractor | None = None,
        keyword_extractor: KeywordExtractor | None = None,
        pii_filter: PiiFilter | None = None,
        settings: Settings | None = None,
        taxonomy: SkillTaxonomy | None = None,
    ) -> None:
        self._sections = section_detector or SectionDetector()
        self._skills = skill_extractor or SkillExtractor()
        self._experience = experience_extractor or ExperienceExtractor()
        self._education = education_extractor or EducationExtractor()
        self._keywords = keyword_extractor or KeywordExtractor()
        self._pii = pii_filter or PiiFilter()
        self._settings = settings or get_settings()
        self._taxonomy = taxonomy or get_taxonomy()
        self._dates = DateRangeParser()

    # ----------------------------------------------------------- public API
    def parse(
        self,
        raw_text: str,
        *,
        extracted: ExtractedText,
        preference: LanguagePreference = LanguagePreference.AUTO,
        today: date | None = None,
    ) -> ParsedCV:
        """Turn extracted CV text into a structured, PII-free profile.

        Raises :class:`EmptyCvError` when the document carries too little text
        to analyse, either because it was short to begin with or because
        nothing but personal data survived redaction.
        """
        cleaned = clean_text(raw_text)
        if len(cleaned) < self._settings.min_extracted_chars:
            logger.warning(
                "cv_below_minimum_length",
                extra={
                    "character_count": len(cleaned),
                    "minimum_characters": self._settings.min_extracted_chars,
                },
            )
            raise EmptyCvError()

        redaction = self._pii.redact(cleaned)
        text = redaction.text
        if not _meaningful_tokens(text):
            logger.warning("cv_without_content_tokens", extra={"character_count": len(text)})
            raise EmptyCvError()

        reference = today or utc_today()
        detection = default_language_detector.detect(text, preference)
        sections = self._sections.detect(text)

        skills = self._skills.extract_from_cv(sections)
        experiences = self._with_technologies(self._experience.extract(sections, today=reference))
        experience_summary = self._experience.summarize(experiences)
        education = self._education.extract(sections, today=reference)
        projects = self._projects(sections, reference)
        certifications = self._certifications(sections)
        spoken_languages = self._spoken_languages(sections)
        keywords = self._keywords_of(sections, text, detection.language)
        word_count = len(text.split())

        parsed = ParsedCV(
            language=detection.language,
            language_confidence=detection.confidence,
            sections=sections,
            skills=skills,
            experiences=experiences,
            education=education,
            projects=projects,
            certifications=certifications,
            spoken_languages=spoken_languages,
            keywords=keywords,
            experience_summary=experience_summary,
            pii_redactions=redaction.summary,
            word_count=word_count,
            page_count=extracted.page_count,
            parse_warnings=self._warnings(
                extracted=extracted,
                sections=sections,
                skills=skills,
                experiences=experiences,
                experience_summary=experience_summary,
                education=education,
                projects=projects,
                language=detection.language,
                word_count=word_count,
            ),
        )
        logger.info(
            "cv_parsed",
            extra={
                "language": parsed.language.value,
                "section_count": len(sections),
                "skill_count": len(skills),
                "experience_count": len(experiences),
                "education_count": len(education),
                "project_count": len(projects),
                "certification_count": len(certifications),
                "keyword_count": len(keywords),
                "word_count": word_count,
                "page_count": extracted.page_count,
                "pii_redactions": redaction.summary.total,
                "warning_count": len(parsed.parse_warnings),
            },
        )
        return parsed

    # ------------------------------------------------------------- projects
    def _projects(self, sections: Sequence[CVSection], reference: date) -> list[ProjectEntry]:
        """Read one entry per block of every PROJECTS section."""
        entries: list[ProjectEntry] = []
        for section in _sections_of(sections, CVSectionType.PROJECTS):
            for block in _project_blocks(section.content):
                entry = self._build_project(block, reference)
                if entry is None:
                    continue
                entries.append(entry)
                if len(entries) >= MAX_PROJECTS:
                    return entries
        return entries

    def _build_project(self, lines: list[str], reference: date) -> ProjectEntry | None:
        block = "\n".join(lines).strip()
        if len(block) < MIN_PROJECT_BLOCK_CHARS:
            return None

        header, body = _split_project_header(lines)
        period = self._dates.parse(header, today=reference) if header is not None else None
        name: str | None = None
        if header is not None:
            without_period = _strip_period(header, period)
            label, remainder = _leading_label(without_period)
            if label is not None:
                name, body = label, [remainder, *body]
            else:
                name = clean_segment(without_period) or None
        elif len(body) == 1:
            # A one line project ("• Ad – açıklama") still has a name in it.
            label, remainder = _leading_label(strip_bullet(body[0]))
            if label is not None:
                name, body = label, [remainder]

        description = "\n".join(strip_bullet(line) for line in body).strip()
        if name is None and not description:
            return None

        technologies = self._canonical_skills(block, EvidenceKind.PROJECT, MAX_PROJECT_TECHNOLOGIES)
        confidence = PROJECT_BASE_CONFIDENCE
        if name:
            confidence += PROJECT_NAME_BONUS
        if len(description) >= MIN_PROJECT_DESCRIPTION_CHARS:
            confidence += PROJECT_DESCRIPTION_BONUS
        if technologies:
            confidence += PROJECT_TECHNOLOGY_BONUS
        if period is not None:
            confidence += PROJECT_PERIOD_BONUS

        return ProjectEntry(
            name=name,
            description=description,
            technologies=technologies,
            period=_to_date_range(period),
            has_quantified_outcome=has_quantified_outcome(block),
            confidence=round(min(1.0, confidence), 4),
        )

    # ----------------------------------------------------------- experience
    def _with_technologies(self, entries: list[ExperienceEntry]) -> list[ExperienceEntry]:
        """Attach the taxonomy skills each experience entry actually names.

        The organisation name is deliberately left out of the scan: a company
        called "Python Yazılım" would otherwise donate a skill nobody claimed.
        """
        enriched: list[ExperienceEntry] = []
        for entry in entries:
            text = join_non_empty([entry.title, entry.description], "\n")
            technologies = self._canonical_skills(
                text, EvidenceKind.EXPERIENCE, MAX_EXPERIENCE_TECHNOLOGIES
            )
            enriched.append(
                entry.model_copy(update={"technologies": technologies}) if technologies else entry
            )
        return enriched

    # ------------------------------------------------------- certifications
    def _certifications(self, sections: Sequence[CVSection]) -> list[CertificationEntry]:
        entries: list[CertificationEntry] = []
        seen: set[str] = set()
        for section in _sections_of(sections, CVSectionType.CERTIFICATIONS):
            for line in split_lines(section.content):
                entry = _build_certification(line)
                if entry is None:
                    continue
                key = fold(entry.name)
                if key in seen:
                    continue
                seen.add(key)
                entries.append(entry)
                if len(entries) >= MAX_CERTIFICATIONS:
                    return entries
        return entries

    # ------------------------------------------------------ spoken languages
    def _spoken_languages(self, sections: Sequence[CVSection]) -> list[str]:
        """Read the LANGUAGES section, skipping programming languages.

        "Diller" is a heading both a spoken-language list and a technology
        list use, so an entry that resolves to a taxonomy skill is dropped:
        it was already collected as a skill and is not a spoken language.
        """
        items: list[str] = []
        seen: set[str] = set()
        for section in _sections_of(sections, CVSectionType.LANGUAGES):
            for line in split_lines(section.content):
                for raw_item in _LANGUAGE_ITEM_SPLIT_RE.split(strip_bullet(line)):
                    item = clean_segment(raw_item)
                    if not item or len(item) > MAX_SPOKEN_LANGUAGE_CHARS:
                        continue
                    if not any(char.isalpha() for char in item):
                        continue
                    if self._is_technical_term(item):
                        continue
                    key = fold(item)
                    if key in seen:
                        continue
                    seen.add(key)
                    items.append(item)
                    if len(items) >= MAX_SPOKEN_LANGUAGES:
                        return items
        return items

    def _is_technical_term(self, item: str) -> bool:
        """True when a "Diller" entry names a technology rather than a language.

        Only a *hard* skill disqualifies an entry. The taxonomy files spoken
        languages such as "İngilizce" under soft skills, so resolving alone
        would throw away the very entries this method exists to collect.
        """
        base = clean_segment(_LANGUAGE_LEVEL_SPLIT_RE.split(item, maxsplit=1)[0])
        definition = self._taxonomy.resolve(base or item)
        return definition is not None and not definition.is_soft_skill

    # -------------------------------------------------------------- keywords
    def _keywords_of(
        self, sections: Sequence[CVSection], text: str, language: Language
    ) -> list[str]:
        """Rank the CV's domain vocabulary, contact block excluded.

        Section *contents* are used rather than the whole document for two
        reasons: the heading lines ("PROJELER", "EĞİTİM") are structural noise
        that would otherwise outrank real terms, and the contact block is where
        the candidate's name sits — a name must never leave this process as a
        keyword. Redaction placeholders are dropped for the same reason.
        """
        body = "\n".join(
            section.content
            for section in sections
            if section.section_type is not CVSectionType.CONTACT
        ).strip()
        candidates = self._keywords.extract(body or text, language, limit=KEYWORD_FETCH_LIMIT)
        usable = [term for term in candidates if not _has_placeholder_token(term)]
        return usable[:KEYWORD_LIMIT]

    # --------------------------------------------------------------- shared
    def _canonical_skills(self, text: str, evidence_kind: EvidenceKind, limit: int) -> list[str]:
        """Canonical names of the hard skills one block of text mentions."""
        if not text.strip():
            return []
        found = self._skills.extract_from_text(text, evidence_kind)
        names = sorted(
            {
                skill.canonical_name
                for skill in found
                if skill.category is not SkillCategory.SOFT_SKILLS
            }
        )
        return names[:limit]

    def _warnings(
        self,
        *,
        extracted: ExtractedText,
        sections: Sequence[CVSection],
        skills: Sequence[Skill],
        experiences: Sequence[ExperienceEntry],
        experience_summary: ExperienceSummary,
        education: Sequence[EducationEntry],
        projects: Sequence[ProjectEntry],
        language: Language,
        word_count: int,
    ) -> list[str]:
        """Collect the human readable reasons why a component may be weak."""
        notes: list[str] = list(extracted.warnings)
        if not any(section.heading for section in sections):
            notes.append(NO_SECTION_WARNING)
        if not _sections_of(sections, CVSectionType.SUMMARY):
            notes.append(NO_SUMMARY_WARNING)
        if not skills:
            notes.append(NO_SKILLS_WARNING)

        has_experience_section = bool(
            _sections_of(sections, CVSectionType.EXPERIENCE)
            or _sections_of(sections, CVSectionType.INTERNSHIP)
        )
        if not has_experience_section:
            notes.append(NO_EXPERIENCE_SECTION_WARNING)
        elif not experiences:
            notes.append(UNREADABLE_EXPERIENCE_WARNING)
        elif not experience_summary.is_determinable:
            notes.append(UNDETERMINED_EXPERIENCE_WARNING)

        if not education:
            notes.append(NO_EDUCATION_WARNING)
        if not projects:
            notes.append(NO_PROJECTS_WARNING)
        if language is Language.UNKNOWN:
            notes.append(LANGUAGE_UNKNOWN_WARNING)
        if word_count < SHORT_CV_WORDS:
            notes.append(SHORT_CV_WARNING)
        return _unique(notes)


# --------------------------------------------------------- module helpers
def _sections_of(sections: Sequence[CVSection], section_type: CVSectionType) -> list[CVSection]:
    """Every section of one kind; a CV may legitimately have several."""
    return [section for section in sections if section.section_type is section_type]


def _meaningful_tokens(text: str) -> list[str]:
    """Content tokens that are not a redaction placeholder."""
    return [token for token in content_tokens(text) if token not in PLACEHOLDER_TOKENS]


def _has_placeholder_token(term: str) -> bool:
    """True when a candidate keyword is built out of redaction placeholders."""
    return any(word in PLACEHOLDER_TOKENS for word in term.split(" "))


def _unique(values: Iterable[str]) -> list[str]:
    """Deduplicate while keeping the first occurrence's position."""
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _project_blocks(content: str) -> list[list[str]]:
    """Group a PROJECTS section into one line group per project.

    ``split_entry_blocks`` keeps a run of bullets together, which is right for
    an experience entry — those bullets are achievements under a job title.
    A projects section written as a flat bullet list has no title lines at
    all, and there each bullet *is* a project, so a headerless all-bullet
    group is split one project per line.
    """
    blocks: list[list[str]] = []
    for block in split_entry_blocks(content):
        if len(block) > 1 and all(is_bullet_line(line) for line in block):
            blocks.extend([line] for line in block)
        else:
            blocks.append(block)
    return blocks


def _split_project_header(lines: Sequence[str]) -> tuple[str | None, list[str]]:
    """Split a project block into its title line and its body lines."""
    if not lines:
        return None, []
    first = lines[0]
    if not is_bullet_line(first) and len(first) <= MAX_PROJECT_NAME_CHARS:
        return first, list(lines[1:])
    return None, list(lines)


def _leading_label(text: str) -> tuple[str | None, str]:
    """Split ``"Ad — açıklama"`` into a short label and the remaining text."""
    match = _LABEL_SPLIT_RE.search(text)
    if match is None:
        return None, text
    label = clean_segment(text[: match.start()])
    remainder = text[match.end() :].strip()
    if not label or not remainder:
        return None, text
    if len(label) > MAX_PROJECT_NAME_CHARS or len(label.split()) > MAX_PROJECT_NAME_WORDS:
        return None, text
    return label, remainder


def _strip_period(line: str, period: ParsedPeriod | None) -> str:
    """Remove the matched date expression so it cannot pose as a project name."""
    if period is None or not period.raw_text:
        return line
    return line.replace(period.raw_text, " ", 1)


def _to_date_range(period: ParsedPeriod | None) -> DateRange | None:
    if period is None:
        return None
    return DateRange(
        start=period.start,
        end=period.end,
        is_current=period.is_current,
        raw_text=period.raw_text,
        confidence=period.confidence,
    )


def _build_certification(line: str) -> CertificationEntry | None:
    """Read one certification line into a name, an issuer and a year."""
    text = strip_bullet(line).strip()
    if not MIN_CERTIFICATION_CHARS <= len(text) <= MAX_CERTIFICATION_LINE_CHARS:
        return None
    year, remainder = _take_year(text)
    segments = [
        segment
        for segment in (clean_segment(part) for part in _CERTIFICATION_SPLIT_RE.split(remainder))
        if segment and any(char.isalpha() for char in segment)
    ]
    if not segments:
        return None
    return CertificationEntry(
        name=segments[0],
        issuer=segments[1] if len(segments) > 1 else None,
        year=year,
    )


def _take_year(text: str) -> tuple[int | None, str]:
    """Pull the issue year out of a certification line, keeping the rest.

    The last year wins: a validity range ("2021 - 2024") is announced by its
    end, and a certificate name that happens to carry a year ("ISO 27001")
    never matches because the pattern only accepts 19xx/20xx.
    """
    matches = [
        match
        for match in _YEAR_RE.finditer(text)
        if MIN_CERTIFICATION_YEAR <= int(match.group(1)) <= MAX_CERTIFICATION_YEAR
    ]
    if not matches:
        return None, text
    last = matches[-1]
    return int(last.group(1)), f"{text[: last.start()]} {text[last.end() :]}"
