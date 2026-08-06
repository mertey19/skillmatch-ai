"""ReportLab rendering of the downloadable PDF report.

Two constraints shape this module. First, Turkish text must survive the
round-trip, which rules out the Type-1 base fonts unless nothing better is
installed, so a Unicode TrueType face is probed for and registered up front.
Second, a report is generated from data that legitimately contains empty
lists (a posting may list no preferred skills at all), therefore every table
builder degrades to a short note instead of emitting a zero-row table.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.platypus import (
    CondPageBreak,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.core.config import Settings, get_settings
from app.core.exceptions import ReportGenerationError
from app.core.logging import get_logger
from app.domain.enums import (
    EducationFitVerdict,
    EmbeddingBackendKind,
    ExperienceFitVerdict,
    Language,
    MatchLevel,
    MatchType,
    RecommendationCategory,
    RecommendationPriority,
)
from app.schemas.matching import SkillMatch, SubScore
from app.schemas.recommendations import Recommendation
from app.schemas.reports import JsonReport

logger = get_logger(__name__)

# ReportLab ships no type information; its flowables, styles and canvas are
# therefore ``Any`` at the boundary. Everything this module *owns* is typed.
Flowable = Any
Story = list[Flowable]

_UNICODE_REGULAR = "ReportSans"
_UNICODE_BOLD = "ReportSans-Bold"

#: Probed in order; the first readable regular face wins. Bold is optional.
_FONT_CANDIDATES: tuple[tuple[Path, Path], ...] = (
    (Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")),
    (Path("C:/Windows/Fonts/segoeui.ttf"), Path("C:/Windows/Fonts/segoeuib.ttf")),
    (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ),
    (
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ),
)

_PAGE_MARGIN = 16 * mm
_CONTENT_WIDTH = A4[0] - 2 * _PAGE_MARGIN
#: Vertical room a section heading needs before it is pushed to the next page.
_SECTION_KEEP_HEIGHT = 42 * mm

_INK = colors.HexColor("#1A1A1A")
_MUTED = colors.HexColor("#6B7280")
_BRAND = colors.HexColor("#1F3864")
_GRID = colors.HexColor("#D5D9E0")
_ZEBRA = colors.HexColor("#F5F6F8")
_GOOD = colors.HexColor("#1E7A45")
_GOOD_TINT = colors.HexColor("#E8F4EC")
_WARN = colors.HexColor("#9A6300")
_WARN_TINT = colors.HexColor("#FBF1DC")
_BAD = colors.HexColor("#B3261E")
_BAD_TINT = colors.HexColor("#FAE9E7")
_NEUTRAL_TINT = colors.HexColor("#EEF1F6")

_EMPTY = "-"

_MATCH_LEVEL_LABELS: Mapping[MatchLevel, str] = {
    MatchLevel.LOW: "Düşük uyum",
    MatchLevel.IMPROVABLE: "Geliştirilebilir",
    MatchLevel.MODERATE: "Orta uyum",
    MatchLevel.STRONG: "Güçlü uyum",
    MatchLevel.EXCELLENT: "Çok güçlü uyum",
}
_MATCH_LEVEL_COLORS: Mapping[MatchLevel, Any] = {
    MatchLevel.LOW: _BAD,
    MatchLevel.IMPROVABLE: _WARN,
    MatchLevel.MODERATE: _WARN,
    MatchLevel.STRONG: _GOOD,
    MatchLevel.EXCELLENT: _GOOD,
}
_EXPERIENCE_VERDICTS: Mapping[ExperienceFitVerdict, str] = {
    ExperienceFitVerdict.EXCEEDS: "Beklentinin üzerinde",
    ExperienceFitVerdict.MEETS: "Karşılıyor",
    ExperienceFitVerdict.PARTIAL: "Kısmen karşılıyor",
    ExperienceFitVerdict.INSUFFICIENT: "Yetersiz",
    ExperienceFitVerdict.NOT_REQUIRED: "İlan süre şartı belirtmemiş",
    ExperienceFitVerdict.UNDETERMINED: "Tespit edilemedi",
}
_EDUCATION_VERDICTS: Mapping[EducationFitVerdict, str] = {
    EducationFitVerdict.MEETS: "Karşılıyor",
    EducationFitVerdict.IN_PROGRESS: "Devam ediyor",
    EducationFitVerdict.PARTIAL: "Kısmen karşılıyor",
    EducationFitVerdict.INSUFFICIENT: "Yetersiz",
    EducationFitVerdict.NOT_REQUIRED: "İlan eğitim şartı belirtmemiş",
    EducationFitVerdict.UNDETERMINED: "Tespit edilemedi",
}
_MATCH_TYPES: Mapping[MatchType, str] = {
    MatchType.EXACT: "Birebir",
    MatchType.NORMALIZED: "Normalleştirilmiş",
    MatchType.ALIAS: "Eş ad",
    MatchType.TOKEN: "Sözcük",
    MatchType.FUZZY: "Bulanık",
    MatchType.SEMANTIC: "Anlamsal",
}
_PRIORITY_LABELS: Mapping[RecommendationPriority, str] = {
    RecommendationPriority.CRITICAL: "Kritik",
    RecommendationPriority.IMPORTANT: "Önemli",
    RecommendationPriority.OPTIONAL: "İsteğe bağlı",
}
_PRIORITY_HEX: Mapping[RecommendationPriority, str] = {
    RecommendationPriority.CRITICAL: "#B3261E",
    RecommendationPriority.IMPORTANT: "#9A6300",
    RecommendationPriority.OPTIONAL: "#1F3864",
}
_CATEGORY_LABELS: Mapping[RecommendationCategory, str] = {
    RecommendationCategory.SKILL_GAP: "Yetkinlik açığı",
    RecommendationCategory.SKILL_VISIBILITY: "Yetkinlik görünürlüğü",
    RecommendationCategory.KEYWORD_COVERAGE: "Anahtar kelime kapsamı",
    RecommendationCategory.EXPERIENCE_FRAMING: "Deneyim sunumu",
    RecommendationCategory.PROJECT_EVIDENCE: "Proje kanıtı",
    RecommendationCategory.EDUCATION: "Eğitim",
    RecommendationCategory.STRUCTURE: "CV yapısı",
}
_LANGUAGE_LABELS: Mapping[Language, str] = {
    Language.TR: "Türkçe",
    Language.EN: "İngilizce",
    Language.UNKNOWN: "Belirlenemedi",
}
_BACKEND_LABELS: Mapping[EmbeddingBackendKind, str] = {
    EmbeddingBackendKind.SENTENCE_TRANSFORMERS: "Sentence-Transformers",
    EmbeddingBackendKind.TRANSFORMERS_MEAN_POOLING: "Transformers (ortalama havuzlama)",
    EmbeddingBackendKind.LEXICAL_TFIDF: "Sözlüksel TF-IDF (yedek)",
}


@dataclass(frozen=True, slots=True)
class _FontFamily:
    """The font names the whole document draws with."""

    regular: str
    bold: str
    is_unicode: bool


@dataclass(frozen=True, slots=True)
class _Theme:
    """Fonts plus the paragraph styles derived from them."""

    fonts: _FontFamily
    styles: Mapping[str, Any]

    def style(self, name: str) -> Any:
        return self.styles[name]


# --------------------------------------------------------------------- fonts
@functools.lru_cache(maxsize=1)
def _report_font_family() -> _FontFamily:
    """Register and return the best available Unicode face.

    Helvetica is the last resort: it covers Latin-1 and therefore most Turkish
    letters, but not ``ğ``/``İ``/``ş``, so falling back is logged as a warning
    rather than silently accepted. Nothing is transliterated either way.
    """
    for regular_path, bold_path in _FONT_CANDIDATES:
        if not regular_path.is_file():
            continue
        try:
            pdfmetrics.registerFont(TTFont(_UNICODE_REGULAR, str(regular_path)))
        except (TTFError, OSError, ValueError) as exc:
            logger.warning(
                "report_font_registration_failed",
                extra={"font_file": regular_path.name, "error_type": type(exc).__name__},
            )
            continue
        bold_name = _register_bold(bold_path)
        pdfmetrics.registerFontFamily(
            _UNICODE_REGULAR,
            normal=_UNICODE_REGULAR,
            bold=bold_name,
            italic=_UNICODE_REGULAR,
            boldItalic=bold_name,
        )
        logger.info(
            "report_font_registered",
            extra={"font_file": regular_path.name, "has_bold": bold_name == _UNICODE_BOLD},
        )
        return _FontFamily(regular=_UNICODE_REGULAR, bold=bold_name, is_unicode=True)

    logger.warning(
        "report_unicode_font_unavailable",
        extra={"fallback": "Helvetica", "probed_paths": len(_FONT_CANDIDATES)},
    )
    return _FontFamily(regular="Helvetica", bold="Helvetica-Bold", is_unicode=False)


def _register_bold(bold_path: Path) -> str:
    """Return the bold face name, falling back to the regular one."""
    if not bold_path.is_file():
        return _UNICODE_REGULAR
    try:
        pdfmetrics.registerFont(TTFont(_UNICODE_BOLD, str(bold_path)))
    except (TTFError, OSError, ValueError) as exc:
        logger.warning(
            "report_bold_font_registration_failed",
            extra={"font_file": bold_path.name, "error_type": type(exc).__name__},
        )
        return _UNICODE_REGULAR
    return _UNICODE_BOLD


def _build_styles(fonts: _FontFamily) -> dict[str, Any]:
    """Derive the document's paragraph styles from the registered fonts."""
    base = getSampleStyleSheet()["BodyText"]
    styles: dict[str, Any] = {
        "title": ParagraphStyle(
            "ReportTitle",
            parent=base,
            fontName=fonts.bold,
            fontSize=19,
            leading=23,
            textColor=_BRAND,
            spaceAfter=2,
        ),
        "subtitle": ParagraphStyle(
            "ReportSubtitle",
            parent=base,
            fontName=fonts.regular,
            fontSize=9.5,
            leading=13,
            textColor=_MUTED,
        ),
        "h1": ParagraphStyle(
            "ReportH1",
            parent=base,
            fontName=fonts.bold,
            fontSize=13,
            leading=17,
            textColor=_BRAND,
            spaceBefore=10,
            spaceAfter=5,
        ),
        "h2": ParagraphStyle(
            "ReportH2",
            parent=base,
            fontName=fonts.bold,
            fontSize=10.5,
            leading=14,
            textColor=_INK,
            spaceBefore=7,
            spaceAfter=3,
        ),
        "body": ParagraphStyle(
            "ReportBody",
            parent=base,
            fontName=fonts.regular,
            fontSize=9.5,
            leading=13.5,
            textColor=_INK,
            spaceAfter=3,
        ),
        "bullet": ParagraphStyle(
            "ReportBullet",
            parent=base,
            fontName=fonts.regular,
            fontSize=9.5,
            leading=13.5,
            textColor=_INK,
            leftIndent=9,
            bulletIndent=1,
            spaceAfter=2,
        ),
        "small": ParagraphStyle(
            "ReportSmall",
            parent=base,
            fontName=fonts.regular,
            fontSize=8,
            leading=11,
            textColor=_MUTED,
        ),
        "score": ParagraphStyle(
            "ReportScore",
            parent=base,
            fontName=fonts.bold,
            fontSize=30,
            leading=34,
            textColor=_BRAND,
        ),
        "cell": ParagraphStyle(
            "ReportCell",
            parent=base,
            fontName=fonts.regular,
            fontSize=8.5,
            leading=11,
            textColor=_INK,
            spaceAfter=0,
        ),
        "cell_head": ParagraphStyle(
            "ReportCellHead",
            parent=base,
            fontName=fonts.bold,
            fontSize=8.5,
            leading=11,
            textColor=colors.white,
            spaceAfter=0,
        ),
    }
    return styles


# ---------------------------------------------------------------- formatting
def _escape(value: str) -> str:
    """Escape the three characters ReportLab's mini-XML parser reacts to."""
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _tr_number(value: float, digits: int) -> str:
    """Format a number with a Turkish decimal comma."""
    return f"{value:.{digits}f}".replace(".", ",")


def _score(value: float) -> str:
    return _tr_number(value, 1)


def _ratio(value: float) -> str:
    return _tr_number(value, 2)


def _percent(value: float) -> str:
    return f"%{value * 100:.0f}"


def _years_label(value: float | None) -> str:
    """Render a required-years figure, never substituting a zero for 'unknown'."""
    return _EMPTY if value is None else f"{_score(value)} yıl"


def _optional_ratio(value: float | None) -> str:
    return _EMPTY if value is None else _ratio(value)


def _optional_text(value: str | None) -> str:
    return value if value else _EMPTY


def _yes_no(value: bool) -> str:
    return "Evet" if value else "Hayır"


def _timestamp(value: datetime) -> str:
    """Render a datetime as UTC; the report never guesses the reader's zone."""
    moment = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    return moment.strftime("%d.%m.%Y %H:%M") + " UTC"


def _optional_timestamp(value: datetime | None) -> str:
    return _EMPTY if value is None else _timestamp(value)


def _join(values: Sequence[str]) -> str:
    return ", ".join(values) if values else _EMPTY


def _duration_label(duration_ms: int | None) -> str:
    """Render a measured pipeline duration in seconds."""
    return _EMPTY if duration_ms is None else f"{_tr_number(duration_ms / 1000, 1)} sn"


def _months_label(months: int | None) -> str:
    """Render a month count as ``2 yıl 4 ay`` without inventing a value."""
    if months is None:
        return _EMPTY
    years, remainder = divmod(months, 12)
    if years and remainder:
        return f"{years} yıl {remainder} ay"
    if years:
        return f"{years} yıl"
    return f"{remainder} ay"


# ------------------------------------------------------------------ builders
def _para(text: str, theme: _Theme, style: str = "body") -> Flowable:
    return Paragraph(_escape(text), theme.style(style))


def _bullet(text: str, theme: _Theme) -> Flowable:
    return Paragraph(_escape(text), theme.style("bullet"), bulletText="\u2022")


def _cell(text: str, theme: _Theme, *, header: bool = False) -> Flowable:
    return Paragraph(_escape(text), theme.style("cell_head" if header else "cell"))


def _table_style(theme: _Theme, header_bg: Any, body_bg: Any) -> Any:
    """Shared grid/padding style; callers extend it with per-row commands."""
    return TableStyle(
        [
            ("FONTNAME", (0, 0), (-1, -1), theme.fonts.regular),
            ("FONTNAME", (0, 0), (-1, 0), theme.fonts.bold),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("TEXTCOLOR", (0, 1), (-1, -1), _INK),
            ("BACKGROUND", (0, 0), (-1, 0), header_bg),
            ("BACKGROUND", (0, 1), (-1, -1), body_bg),
            ("GRID", (0, 0), (-1, -1), 0.4, _GRID),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ]
    )


def _table(rows: list[list[Flowable]], widths: list[float], style: Any) -> Flowable:
    table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(style)
    return table


def _key_value_table(pairs: Sequence[tuple[str, str]], theme: _Theme) -> Story:
    """Two-column facts table; renders a note instead of an empty grid."""
    if not pairs:
        return [_para("Bu bölüm için kayıt bulunmuyor.", theme, "small")]
    rows: list[list[Flowable]] = [[_cell(key, theme), _cell(value, theme)] for key, value in pairs]
    style = TableStyle(
        [
            ("FONTNAME", (0, 0), (-1, -1), theme.fonts.regular),
            ("FONTNAME", (0, 0), (0, -1), theme.fonts.bold),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("TEXTCOLOR", (0, 0), (-1, -1), _INK),
            ("BACKGROUND", (0, 0), (0, -1), _NEUTRAL_TINT),
            ("GRID", (0, 0), (-1, -1), 0.4, _GRID),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ]
    )
    table = Table(rows, colWidths=[58 * mm, _CONTENT_WIDTH - 58 * mm], hAlign="LEFT")
    table.setStyle(style)
    return [table]


# ------------------------------------------------------------------ sections
def _cover_section(report: JsonReport, theme: _Theme, settings: Settings) -> Story:
    """Title block, headline score and the analysis fact sheet."""
    metadata = report.metadata
    level = report.score.match_level
    story: Story = [
        _para(f"{settings.app_name} - CV / İş İlanı Uyum Raporu", theme, "title"),
        _para(
            f"Rapor sürümü {report.report_version} | Analiz {metadata.analysis_id} | "
            f"Oluşturulma {_timestamp(report.generated_at)}",
            theme,
            "subtitle",
        ),
        Spacer(1, 7 * mm),
    ]

    headline = Table(
        [
            [
                Paragraph(_escape(_score(report.score.overall_score)), theme.style("score")),
                Paragraph(
                    f"<b>{_escape(_MATCH_LEVEL_LABELS[level])}</b><br/>"
                    f"100 üzerinden genel uyum puanı<br/>"
                    f"Genel güven: {_escape(_ratio(report.score.overall_confidence))} "
                    f"({_escape(report.score.confidence_level.value)})",
                    theme.style("body"),
                ),
            ]
        ],
        colWidths=[34 * mm, _CONTENT_WIDTH - 34 * mm],
        hAlign="LEFT",
    )
    headline.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _NEUTRAL_TINT),
                ("LINEBEFORE", (0, 0), (0, -1), 3, _MATCH_LEVEL_COLORS[level]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(headline)
    story.append(Spacer(1, 4 * mm))
    story.append(_para(report.explanation.summary, theme))
    story.append(Spacer(1, 3 * mm))

    model = metadata.model_info
    pairs: list[tuple[str, str]] = [
        ("Analiz kimliği", metadata.analysis_id),
        ("Başlangıç", _timestamp(metadata.created_at)),
        ("Tamamlanma", _optional_timestamp(metadata.completed_at)),
        ("Süre", _duration_label(metadata.duration_ms)),
        ("Saklama sonu", _timestamp(metadata.expires_at)),
        ("Dil tercihi", metadata.options.language_preference.value),
        ("CV belgesi", _document_label(report, source="cv")),
        ("İlan belgesi", _document_label(report, source="job")),
        (
            "Model",
            f"{_BACKEND_LABELS[model.embedding_backend]} | {model.model_name}",
        ),
        (
            "Sürümler",
            f"Taksonomi {model.taxonomy_version} | Puanlama {model.scoring_version}",
        ),
    ]
    if metadata.demo_scenario_id is not None:
        pairs.append(("Demo senaryosu", metadata.demo_scenario_id))
    if model.is_degraded:
        pairs.append(
            (
                "Kısıtlı mod",
                "Transformer modeli kullanılamadı, sözlüksel yedek devrede. "
                + _optional_text(model.degradation_reason),
            )
        )

    story.append(_para("Analiz künyesi", theme, "h2"))
    story.extend(_key_value_table(pairs, theme))
    return story


def _document_label(report: JsonReport, *, source: str) -> str:
    """Describe an uploaded document with metadata only, never its name."""
    document = report.metadata.cv_document if source == "cv" else report.metadata.job_document
    if document is None:
        return _EMPTY
    pages = _EMPTY if document.page_count is None else str(document.page_count)
    return (
        f"{document.file_format.value.upper()} | {document.size_bytes} bayt | "
        f"{pages} sayfa | {document.character_count} karakter | "
        f"{_LANGUAGE_LABELS[document.detected_language]}"
    )


def _score_section(report: JsonReport, theme: _Theme) -> Story:
    """Weighted sub-score table plus each component's own explanation."""
    story: Story = [_para("1. Puan dağılımı", theme, "h1")]
    sub_scores = report.score.sub_scores
    if not sub_scores:
        story.append(_para("Hiçbir alt bileşen hesaplanamadı.", theme))
        return story

    header = ["Bileşen", "Puan", "Ağırlık", "Katkı", "Güven", "Veri"]
    rows: list[list[Flowable]] = [[_cell(text, theme, header=True) for text in header]]
    commands: list[tuple[Any, ...]] = []
    for index, item in enumerate(sub_scores, start=1):
        rows.append(
            [
                _cell(item.label_tr, theme),
                _cell(_score(item.score), theme),
                _cell(_percent(item.weight), theme),
                _cell(_score(item.weighted_points), theme),
                _cell(_ratio(item.confidence), theme),
                _cell("Var" if item.data_available else "Yok", theme),
            ]
        )
        if not item.data_available:
            commands.append(("BACKGROUND", (0, index), (-1, index), _ZEBRA))

    style = _table_style(theme, _BRAND, colors.white)
    for command in commands:
        style.add(*command)
    widths = [58 * mm, 20 * mm, 24 * mm, 24 * mm, 24 * mm, _CONTENT_WIDTH - 150 * mm]
    story.append(_table(rows, widths, style))
    story.append(Spacer(1, 3 * mm))

    story.append(_para("Bileşen açıklamaları", theme, "h2"))
    for item in sub_scores:
        story.append(_bullet(f"{item.label_tr}: {item.explanation}", theme))

    without_data = [
        _component_label(report.score.sub_scores, component.value)
        for component in report.score.components_without_data
    ]
    if without_data:
        story.append(Spacer(1, 2 * mm))
        story.append(
            _para(
                "Veri bulunmayan bileşenler puanı düşürmez; ağırlıkları kalan "
                f"bileşenlere dağıtılmıştır: {_join(without_data)}.",
                theme,
                "small",
            )
        )
    return story


def _component_label(sub_scores: Sequence[SubScore], component_value: str) -> str:
    """Map a component identifier onto the Turkish label already computed."""
    for item in sub_scores:
        if item.component.value == component_value:
            return item.label_tr
    return component_value


def _skill_table(matches: Sequence[SkillMatch], theme: _Theme, tint: Any, accent: Any) -> Story:
    """Colour-coded requirement table; empty input yields a short note."""
    if not matches:
        return [_para("Bu grupta kayıt bulunmuyor.", theme, "small")]
    header = ["Yetkinlik", "İlandaki terim", "CV'deki karşılığı", "Eşleşme", "Güven"]
    rows: list[list[Flowable]] = [[_cell(text, theme, header=True) for text in header]]
    for match in matches:
        match_type = _EMPTY if match.match_type is None else _MATCH_TYPES[match.match_type]
        rows.append(
            [
                _cell(match.canonical_skill, theme),
                _cell(match.job_skill, theme),
                _cell(_optional_text(match.cv_skill), theme),
                _cell(match_type, theme),
                _cell(_ratio(match.confidence), theme),
            ]
        )
    style = _table_style(theme, accent, tint)
    widths = [46 * mm, 38 * mm, 38 * mm, 28 * mm, _CONTENT_WIDTH - 150 * mm]
    return [_table(rows, widths, style)]


def _skills_section(report: JsonReport, theme: _Theme) -> Story:
    """All six requirement buckets plus the CV's extra strengths."""
    skills = report.skills
    story: Story = [
        _para("2. Yetkinlik eşleşmesi", theme, "h1"),
        _para(
            f"Zorunlu yetkinlik sayısı: {skills.required_total} "
            f"(eşleşen {len(skills.matched_required)}, kısmi {len(skills.partial_required)}, "
            f"eksik {len(skills.missing_required)}). "
            f"Tercih edilen yetkinlik sayısı: {skills.preferred_total} "
            f"(eşleşen {len(skills.matched_preferred)}, kısmi {len(skills.partial_preferred)}, "
            f"eksik {len(skills.missing_preferred)}).",
            theme,
        ),
    ]
    groups: tuple[tuple[str, Sequence[SkillMatch], Any, Any], ...] = (
        ("Zorunlu - eşleşen", skills.matched_required, _GOOD_TINT, _GOOD),
        ("Zorunlu - kısmi eşleşen", skills.partial_required, _WARN_TINT, _WARN),
        ("Zorunlu - eksik", skills.missing_required, _BAD_TINT, _BAD),
        ("Tercih edilen - eşleşen", skills.matched_preferred, _GOOD_TINT, _GOOD),
        ("Tercih edilen - kısmi eşleşen", skills.partial_preferred, _WARN_TINT, _WARN),
        ("Tercih edilen - eksik", skills.missing_preferred, _BAD_TINT, _BAD),
        ("İlanda istenmeyen güçlü yönler", skills.additional_cv_skills, _NEUTRAL_TINT, _BRAND),
    )
    for title, matches, tint, accent in groups:
        story.append(_para(f"{title} ({len(matches)})", theme, "h2"))
        story.extend(_skill_table(matches, theme, tint, accent))
    return story


def _experience_education_section(report: JsonReport, theme: _Theme) -> Story:
    """Experience, education, keyword and project verdicts side by side."""
    experience = report.experience
    education = report.education
    keywords = report.keywords
    projects = report.projects

    story: Story = [_para("3. Deneyim, eğitim ve kapsam", theme, "h1")]

    story.append(_para("Deneyim uyumu", theme, "h2"))
    story.extend(
        _key_value_table(
            [
                ("Sonuç", _EXPERIENCE_VERDICTS[experience.verdict]),
                ("İstenen süre", _years_label(experience.required_years)),
                ("Tespit edilen süre", _months_label(experience.detected_months)),
                ("Staj süresi", _months_label(experience.internship_months)),
                ("Alan benzerliği", _optional_ratio(experience.relevant_experience_similarity)),
                ("Puan / güven", f"{_score(experience.score)} / {_ratio(experience.confidence)}"),
                ("Açıklama", experience.explanation),
            ],
            theme,
        )
    )

    story.append(_para("Eğitim uyumu", theme, "h2"))
    story.extend(
        _key_value_table(
            [
                ("Sonuç", _EDUCATION_VERDICTS[education.verdict]),
                ("İstenen seviye", _optional_text(education.required_level)),
                ("Tespit edilen seviye", _optional_text(education.detected_level)),
                (
                    "Alan eşleşmesi",
                    _EMPTY if education.field_match is None else _yes_no(education.field_match),
                ),
                ("Eşleşen alanlar", _join(education.matched_fields)),
                ("Devam ediyor", _yes_no(education.is_ongoing)),
                ("Puan / güven", f"{_score(education.score)} / {_ratio(education.confidence)}"),
                ("Açıklama", education.explanation),
            ],
            theme,
        )
    )

    story.append(_para("Anahtar kelime kapsamı", theme, "h2"))
    story.extend(
        _key_value_table(
            [
                ("Kapsama oranı", _percent(keywords.coverage_ratio)),
                ("Puan / güven", f"{_score(keywords.score)} / {_ratio(keywords.confidence)}"),
                ("CV'de geçenler", _join(keywords.covered_keywords)),
                ("CV'de bulunmayanlar", _join(keywords.missing_keywords)),
            ],
            theme,
        )
    )

    story.append(_para("Proje uygunluğu", theme, "h2"))
    story.extend(
        _key_value_table(
            [
                ("CV'de proje bölümü", _yes_no(projects.has_projects)),
                ("En yüksek benzerlik", _optional_ratio(projects.best_similarity)),
                ("Teknoloji örtüşmesi", _percent(projects.technology_overlap_ratio)),
                ("Puan / güven", f"{_score(projects.score)} / {_ratio(projects.confidence)}"),
            ],
            theme,
        )
    )
    if projects.items:
        header = ["Proje", "Benzerlik", "Ortak teknolojiler", "Ölçülebilir sonuç"]
        rows: list[list[Flowable]] = [[_cell(text, theme, header=True) for text in header]]
        for item in projects.items:
            rows.append(
                [
                    _cell(_optional_text(item.project_name), theme),
                    _cell(_ratio(item.similarity), theme),
                    _cell(_join(item.shared_technologies), theme),
                    _cell(_yes_no(item.has_quantified_outcome), theme),
                ]
            )
        widths = [52 * mm, 24 * mm, 70 * mm, _CONTENT_WIDTH - 146 * mm]
        story.append(Spacer(1, 2 * mm))
        story.append(_table(rows, widths, _table_style(theme, _BRAND, colors.white)))
    return story


def _explanation_section(report: JsonReport, theme: _Theme) -> Story:
    """Strengths, gaps, contributors and every data-quality caveat."""
    explanation = report.explanation
    story: Story = [_para("4. Gerekçe", theme, "h1"), _para(explanation.summary, theme)]

    blocks = (
        ("Güçlü yönler", explanation.strengths),
        ("Açıklar", explanation.gaps),
        ("Puanı en çok yükselten bileşenler", explanation.top_contributors),
        ("Puanı en çok düşüren bileşenler", explanation.top_detractors),
    )
    for title, items in blocks:
        story.append(_para(f"{title} ({len(items)})", theme, "h2"))
        if not items:
            story.append(_para("Bu başlıkta kayıt bulunmuyor.", theme, "small"))
            continue
        for item in items:
            impact = "" if item.impact is None else f" (etki: {_score(item.impact)} puan)"
            story.append(_bullet(f"{item.title}: {item.detail}{impact}", theme))

    story.append(_para("Güveni düşük alanlar", theme, "h2"))
    if explanation.low_confidence_areas:
        for note in explanation.low_confidence_areas:
            story.append(_bullet(note, theme))
    else:
        story.append(_para("Güveni düşük bir alan tespit edilmedi.", theme, "small"))

    story.append(_para("Veri kalitesi notları", theme, "h2"))
    if explanation.data_quality_notes:
        for note in explanation.data_quality_notes:
            story.append(_bullet(note, theme))
    else:
        story.append(_para("Veri kalitesiyle ilgili bir not bulunmuyor.", theme, "small"))
    return story


def _recommendation_block(item: Recommendation, theme: _Theme) -> Flowable:
    """One recommendation kept on a single page."""
    parts: Story = [
        Paragraph(
            f"<b>{_escape(item.title)}</b> "
            f"<font size=8 color='#6B7280'>[{_escape(_CATEGORY_LABELS[item.category])}]</font>",
            theme.style("body"),
        ),
        _para(item.detail, theme),
        _para(f"Gerekçe: {item.reason}", theme, "small"),
    ]
    if item.related_skills:
        parts.append(_para(f"İlgili yetkinlikler: {_join(item.related_skills)}", theme, "small"))
    if item.expected_impact:
        parts.append(_para(f"Beklenen etki: {item.expected_impact}", theme, "small"))
    parts.append(Spacer(1, 2.5 * mm))
    return KeepTogether(parts)


def _recommendations_section(report: JsonReport, theme: _Theme) -> Story:
    """Recommendations grouped by priority, in the order the engine sorted them."""
    bundle = report.recommendations
    story: Story = [
        _para("5. Öneriler", theme, "h1"),
        _para(
            f"Toplam {len(bundle.items)} öneri: {bundle.critical_count} kritik, "
            f"{bundle.important_count} önemli, {bundle.optional_count} isteğe bağlı. "
            "Öneriler, sahip olmadığınız bir yetkinliği CV'ye eklemenizi değil, "
            "kazanıp kanıtlamanızı hedefler.",
            theme,
        ),
    ]
    if not bundle.items:
        story.append(_para("Bu analiz için öneri üretilmedi.", theme, "small"))
        return story

    for priority in (
        RecommendationPriority.CRITICAL,
        RecommendationPriority.IMPORTANT,
        RecommendationPriority.OPTIONAL,
    ):
        group = [item for item in bundle.items if item.priority is priority]
        if not group:
            continue
        story.append(
            Paragraph(
                f"<font color='{_PRIORITY_HEX[priority]}'>"
                f"{_escape(_PRIORITY_LABELS[priority])}</font> ({len(group)})",
                theme.style("h2"),
            )
        )
        story.extend(_recommendation_block(item, theme) for item in group)
    return story


def _weight_order(report: JsonReport) -> list[str]:
    """List weight keys in sub-score order, then any extras alphabetically.

    Following the sub-score order keeps the methodology table aligned with the
    score table on page one; the alphabetical tail keeps the output stable even
    if a weight has no matching sub-score.
    """
    weights = report.score.weights_used
    ordered: list[str] = [
        item.component.value for item in report.score.sub_scores if item.component.value in weights
    ]
    seen = set(ordered)
    ordered.extend(sorted(key for key in weights if key not in seen))
    return ordered


def _methodology_section(report: JsonReport, theme: _Theme, settings: Settings) -> Story:
    """Explain how the numbers above were produced, with the real thresholds."""
    weights = report.score.weights_used
    story: Story = [
        _para("6. Yöntem", theme, "h1"),
        _para(
            "Genel puan, yedi alt bileşenin ağırlıklı toplamıdır. Bir bileşen için "
            "yeterli veri yoksa o bileşen sıfır puan almaz; ağırlığı kalan "
            "bileşenlere oranlarıyla dağıtılır. Aşağıdaki tablo, bu analizde "
            "fiilen kullanılan ağırlıkları gösterir.",
            theme,
        ),
    ]
    if weights:
        header = ["Bileşen", "Kullanılan ağırlık"]
        rows: list[list[Flowable]] = [[_cell(text, theme, header=True) for text in header]]
        for key in _weight_order(report):
            rows.append(
                [
                    _cell(_component_label(report.score.sub_scores, key), theme),
                    _cell(_percent(weights[key]), theme),
                ]
            )
        widths = [110 * mm, _CONTENT_WIDTH - 110 * mm]
        story.append(_table(rows, widths, _table_style(theme, _BRAND, colors.white)))
        story.append(Spacer(1, 2.5 * mm))
    else:
        story.append(_para("Ağırlık bilgisi bu raporda yer almıyor.", theme, "small"))

    story.append(
        _para(
            "Semantik benzerlik tek bir 'tüm CV - tüm ilan' karşılaştırmasıyla "
            "değil, özet, deneyim, proje ve beceri bağlamı üzerinden dört ayrı "
            "karşılaştırmayla hesaplanır. Ham kosinüs benzerliği "
            f"{_ratio(settings.semantic_floor)} - {_ratio(settings.semantic_ceiling)} "
            "aralığına göre kalibre edilir, çünkü ilgisiz iki teknik metin bile "
            "sıfırdan belirgin biçimde yüksek bir benzerlik üretir.",
            theme,
        )
    )
    story.append(
        _para(
            f"Bir yetkinlik eşleşmesi {_ratio(settings.skill_match_threshold)} güven "
            f"eşiğinin üzerindeyse 'eşleşen', "
            f"{_ratio(settings.partial_match_threshold)} ile bu eşik arasındaysa "
            "'kısmi' sayılır. Eşleşmenin güveni, onu üreten tekniğin tavanını "
            "aşamaz: birebir eşleşme en yüksek, anlamsal eşleşme en düşük tavana "
            "sahiptir.",
            theme,
        )
    )
    story.append(
        _para(
            "Puanlama yalnızca ilanın açıkça istediği nitelikleri dikkate alır. "
            "Üniversite adı, prestij veya sıralaması; cinsiyet, yaş, uyruk, "
            "medeni durum gibi demografik veriler hiçbir alt skora girmez.",
            theme,
        )
    )
    return story


def _privacy_section(report: JsonReport, theme: _Theme) -> Story:
    """The privacy notice and the non-decision disclaimer."""
    privacy = report.privacy
    return [
        _para("7. Gizlilik ve sorumluluk", theme, "h1"),
        _para(privacy.statement_tr, theme),
        _para(privacy.statement_en, theme, "small"),
        Spacer(1, 2 * mm),
        *_key_value_table(
            [
                ("Kişisel bilgi maskeleme", _yes_no(privacy.pii_redacted)),
                ("Ham belge metni", _yes_no(privacy.raw_text_included)),
                ("Saklama sonu", _timestamp(report.metadata.expires_at)),
            ],
            theme,
        ),
        Spacer(1, 2.5 * mm),
        _para(report.disclaimer_tr, theme),
    ]


# --------------------------------------------------------------------- render
def _page_decorator(report: JsonReport, theme: _Theme) -> Callable[[Any, Any], None]:
    """Return the per-page footer painter bound to this report's facts."""
    generated = _timestamp(report.generated_at)
    masking = (
        "Kişisel bilgiler maskelenmiştir."
        if report.privacy.pii_redacted
        else "Kişisel bilgi maskeleme bu kurulumda kapalıdır."
    )
    identifier = report.metadata.analysis_id

    def draw(canvas: Any, document: Any) -> None:
        canvas.saveState()
        canvas.setFont(theme.fonts.regular, 7.5)
        canvas.setFillColor(_MUTED)
        canvas.setStrokeColor(_GRID)
        canvas.line(_PAGE_MARGIN, 15 * mm, A4[0] - _PAGE_MARGIN, 15 * mm)
        canvas.drawString(_PAGE_MARGIN, 11 * mm, f"Analiz {identifier} | {generated}")
        canvas.drawRightString(A4[0] - _PAGE_MARGIN, 11 * mm, f"Sayfa {document.page}")
        canvas.drawString(_PAGE_MARGIN, 7.5 * mm, f"{masking} Bu rapor ham belge metni içermez.")
        canvas.restoreState()

    return draw


def render_pdf_report(report: JsonReport, *, settings: Settings | None = None) -> bytes:
    """Render the JSON report as a self-contained, printable PDF.

    Any ReportLab or layout failure is converted into
    :class:`ReportGenerationError` so the API never leaks a stack trace or a
    font path to the client.
    """
    active = settings or get_settings()
    buffer = BytesIO()
    try:
        theme = _Theme(fonts=_report_font_family(), styles=_build_styles(_report_font_family()))
        document = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=_PAGE_MARGIN,
            rightMargin=_PAGE_MARGIN,
            topMargin=14 * mm,
            bottomMargin=20 * mm,
            title="CV / İş İlanı Uyum Raporu",
            author=active.app_name,
            subject=f"Analiz {report.metadata.analysis_id}",
            creator=f"{active.app_name} {active.app_version}",
        )
        sections: tuple[Story, ...] = (
            _cover_section(report, theme, active),
            _score_section(report, theme),
            _skills_section(report, theme),
            _experience_education_section(report, theme),
            _explanation_section(report, theme),
            _recommendations_section(report, theme),
            _methodology_section(report, theme, active),
            _privacy_section(report, theme),
        )
        story: Story = list(sections[0])
        for section in sections[1:]:
            # Keep a section heading with at least a few lines of its body
            # instead of forcing a break and leaving half-empty pages.
            story.append(CondPageBreak(_SECTION_KEEP_HEIGHT))
            story.extend(section)
        painter = _page_decorator(report, theme)
        document.build(story, onFirstPage=painter, onLaterPages=painter)
    except Exception as exc:
        logger.exception(
            "pdf_report_render_failed",
            extra={"analysis_id": report.metadata.analysis_id, "error_type": type(exc).__name__},
        )
        raise ReportGenerationError from exc

    payload = buffer.getvalue()
    if not payload:
        logger.error(
            "pdf_report_empty",
            extra={"analysis_id": report.metadata.analysis_id},
        )
        raise ReportGenerationError
    logger.info(
        "pdf_report_rendered",
        extra={
            "analysis_id": report.metadata.analysis_id,
            "size_bytes": len(payload),
            "unicode_font": _report_font_family().is_unicode,
        },
    )
    return payload
