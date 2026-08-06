"""Assembly of the downloadable JSON report.

The JSON artefact is a *result* export, not a document export: it repackages
what the pipeline already computed and deliberately drops the parsed CV and
posting structures so that no reconstructed document text can leave the
process through a report download.
"""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.exceptions import ReportGenerationError
from app.core.logging import get_logger
from app.schemas.analysis import AnalysisResult
from app.schemas.reports import JsonReport, ReportPrivacyNotice

logger = get_logger(__name__)

#: Bumped whenever the exported shape changes in a non-additive way.
REPORT_VERSION = "1.0"

_PRIVACY_REDACTED_TR = (
    "Bu rapor yalnızca analiz çıktısını içerir; yüklenen belgenin ham metni "
    "saklanmaz ve rapora eklenmez. Kanıt alıntılarındaki e-posta, telefon, "
    "adres, kimlik numarası ve doğum tarihi gibi kişisel bilgiler analiz "
    "sırasında maskelenmiştir. Cinsiyet, yaş, uyruk, medeni durum gibi "
    "demografik veriler puanlamaya hiçbir şekilde dahil edilmemiştir."
)
_PRIVACY_REDACTED_EN = (
    "This report contains analysis output only; the raw text of the uploaded "
    "document is neither stored nor included. Personal data such as e-mail "
    "addresses, phone numbers, postal addresses, national identifiers and "
    "dates of birth were masked in the evidence excerpts during analysis. "
    "Demographic attributes never contribute to any score."
)
_PRIVACY_DISABLED_TR = (
    "Bu rapor yalnızca analiz çıktısını içerir; yüklenen belgenin ham metni "
    "saklanmaz. Ancak bu kurulumda kanıt alıntılarında kişisel bilgi "
    "maskeleme kapatılmıştır (REDACT_PII_IN_REPORTS=false); raporu "
    "paylaşmadan önce içeriği gözden geçirin."
)
_PRIVACY_DISABLED_EN = (
    "This report contains analysis output only; the raw text of the uploaded "
    "document is not stored. Personal-data masking of evidence excerpts is "
    "however disabled in this deployment (REDACT_PII_IN_REPORTS=false); "
    "review the content before sharing the report."
)


def build_json_report(result: AnalysisResult, *, settings: Settings | None = None) -> JsonReport:
    """Repackage a finished analysis as the downloadable JSON artefact.

    Everything in the returned report is copied from ``result``; nothing is
    recomputed here, so a report can never disagree with the analysis it was
    generated from.
    """
    active = settings or get_settings()
    pii_redacted = active.redact_pii_in_reports
    try:
        privacy = ReportPrivacyNotice(
            statement_tr=_PRIVACY_REDACTED_TR if pii_redacted else _PRIVACY_DISABLED_TR,
            statement_en=_PRIVACY_REDACTED_EN if pii_redacted else _PRIVACY_DISABLED_EN,
            pii_redacted=pii_redacted,
            raw_text_included=False,
        )
        report = JsonReport(
            report_version=REPORT_VERSION,
            generated_at=datetime.now(UTC),
            metadata=result.metadata,
            score=result.score,
            skills=result.skills,
            experience=result.experience,
            education=result.education,
            keywords=result.keywords,
            projects=result.projects,
            explanation=result.explanation,
            recommendations=result.recommendations,
            privacy=privacy,
        )
    except ValidationError as exc:
        logger.error(
            "json_report_build_failed",
            extra={
                "analysis_id": result.analysis_id,
                "error_type": type(exc).__name__,
                "error_count": exc.error_count(),
            },
        )
        raise ReportGenerationError from exc

    logger.info(
        "json_report_built",
        extra={
            "analysis_id": result.analysis_id,
            "sub_score_count": len(report.score.sub_scores),
            "recommendation_count": len(report.recommendations.items),
            "pii_redacted": pii_redacted,
        },
    )
    return report
