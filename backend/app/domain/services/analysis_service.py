"""End-to-end orchestration of one CV ↔ job-posting analysis.

Every other module in this package answers a single question; this service is
the only place that knows the *order* those questions must be asked in, and it
is therefore also the only place that can report honest progress. Each stage is
published to the repository **before** its work starts, so a client polling the
status endpoint sees where the pipeline actually is rather than an interpolated
timer.

Three properties are deliberately enforced here and nowhere else:

* **No leakage.** Nothing but counters, formats and durations reaches a log
  line, and the exception path never copies an unexpected exception's message
  into the stored :class:`ErrorDetail` — that message could quote the document.
* **Bounded work.** The configured analysis timeout is checked at every stage
  boundary. A worker thread cannot be pre-empted, so cancelling the awaiting
  coroutine would leak a running thread while releasing the concurrency slot;
  checking a deadline instead bounds the overrun to one stage and keeps the
  semaphore honest.
* **Bounded memory.** The analysis-scoped embedding cache holds document text,
  so it is cleared in a ``finally`` whatever happens.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AnalysisNotFoundError,
    AnalysisTimeoutError,
    AppError,
    BadRequestError,
    ErrorCode,
    JobInputRequiredError,
)
from app.core.logging import get_logger, get_request_id
from app.domain.enums import AnalysisStage, CVSectionType, DocumentFormat
from app.matching.education_matcher import EducationMatcher
from app.matching.experience_matcher import ExperienceMatcher
from app.matching.explanation_generator import ExplanationGenerator
from app.matching.keyword_matcher import KeywordMatcher
from app.matching.project_matcher import ProjectMatcher
from app.matching.score_calculator import ScoreCalculator
from app.matching.semantic_matcher import SemanticMatcher
from app.matching.skill_matcher import SkillMatcher
from app.nlp.embedding_service import EmbeddingService
from app.nlp.keyword_extractor import KeywordExtractor
from app.nlp.model_manager import ModelManager, get_model_manager
from app.nlp.taxonomy import SkillTaxonomy, get_taxonomy
from app.parsers.cv_parser import CVParser
from app.parsers.job_parser import JobParser
from app.parsers.text_extractor import ExtractedText, extract_text
from app.privacy.file_validator import ValidatedUpload
from app.recommendations.recommendation_engine import RecommendationEngine
from app.repositories.in_memory_analysis_repository import AnalysisRecord, AnalysisRepository
from app.schemas.analysis import (
    AnalysisMetadata,
    AnalysisOptions,
    AnalysisResult,
    DocumentMetadata,
    ModelInfo,
)
from app.schemas.common import ErrorDetail
from app.schemas.cv import ParsedCV
from app.schemas.job import ParsedJobDescription
from app.schemas.matching import (
    EducationMatchResult,
    ExperienceMatchResult,
    KeywordCoverageResult,
    MatchExplanation,
    MatchScoreBreakdown,
    ProjectRelevanceResult,
    SemanticMatchResult,
    SkillMatchReport,
)
from app.schemas.recommendations import RecommendationBundle

logger = get_logger(__name__)

__all__ = ["SCORING_VERSION", "AnalysisService"]

#: Version of the scoring contract implemented by ``docs/scoring.md``. It is
#: reported with every result so an archived report stays interpretable after
#: the formula changes.
SCORING_VERSION = "1.0"

#: Appended to the posting's warnings when the caller sent both a file and a
#: pasted text: the file wins, and the user is told which input was used.
BOTH_JOB_INPUTS_WARNING = "Hem iş ilanı metni hem dosya gönderildi; dosya kullanıldı."

#: How many CV terms are handed to the keyword matcher as its haystack. Wider
#: than the list published on ``ParsedCV.keywords`` on purpose: a term only has
#: to be *recognised* here, it is never shown to the user.
CV_HAYSTACK_KEYWORD_LIMIT = 60


@dataclass(frozen=True, slots=True)
class _Deadline:
    """Wall-clock budget for one pipeline run, checked at stage boundaries."""

    started_at: float
    limit_seconds: float

    @property
    def elapsed_seconds(self) -> float:
        return time.monotonic() - self.started_at

    @property
    def is_expired(self) -> bool:
        return self.elapsed_seconds > self.limit_seconds


@dataclass(frozen=True, slots=True)
class _JobInput:
    """The posting text that was analysed plus how it reached the pipeline.

    Both delivery routes — an uploaded file and a pasted string — have to end
    up in the same ``DocumentMetadata`` shape, so the differences are resolved
    once, here, instead of at every place that needs one of these numbers.
    """

    text: str
    file_format: DocumentFormat
    size_bytes: int
    page_count: int | None
    character_count: int
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _MatchOutputs:
    """Everything the matching stage produced, carried to the assembly stage."""

    skills: SkillMatchReport
    semantic: SemanticMatchResult
    experience: ExperienceMatchResult
    education: EducationMatchResult
    keywords: KeywordCoverageResult
    projects: ProjectRelevanceResult
    breakdown: MatchScoreBreakdown
    explanation: MatchExplanation


class AnalysisService:
    """Runs the pipeline and keeps the repository's view of it truthful.

    The collaborators that hold no per-analysis state are built once and reused
    across runs; the ones that cache document-derived data (the embedding
    service and every matcher hanging off it) are rebuilt per analysis and torn
    down in a ``finally``.
    """

    def __init__(
        self,
        *,
        repository: AnalysisRepository,
        model_manager: ModelManager | None = None,
        settings: Settings | None = None,
        taxonomy: SkillTaxonomy | None = None,
    ) -> None:
        self._repository = repository
        self._model_manager = model_manager or get_model_manager()
        self._settings = settings or get_settings()
        self._taxonomy = taxonomy or get_taxonomy()

        self._cv_parser = CVParser(settings=self._settings, taxonomy=self._taxonomy)
        self._job_parser = JobParser(settings=self._settings)
        self._keyword_extractor = KeywordExtractor(taxonomy=self._taxonomy)
        self._keyword_matcher = KeywordMatcher(settings=self._settings)
        self._score_calculator = ScoreCalculator(self._settings)
        self._explanations = ExplanationGenerator()
        self._recommendations = RecommendationEngine(self._settings)
        #: Caps how many pipelines share the CPU; the transformer backend is
        #: single-process and two concurrent runs already saturate it.
        self._semaphore = asyncio.Semaphore(self._settings.max_concurrent_analyses)

    # --------------------------------------------------------------- public
    async def create_analysis(
        self,
        *,
        cv_upload: ValidatedUpload,
        job_upload: ValidatedUpload | None,
        job_text: str | None,
        options: AnalysisOptions,
        demo_scenario_id: str | None = None,
    ) -> AnalysisRecord:
        """Register a queued analysis after checking that its inputs are usable.

        The heavy work is *not* started here: the caller schedules
        :meth:`run_pipeline` as a background task so the HTTP request can return
        ``202`` immediately. Rejecting a missing or oversized posting up front
        keeps the client from polling a run that was doomed before it began.
        """
        self._require_job_input(job_upload, job_text)
        record = self._repository.create(options=options, demo_scenario_id=demo_scenario_id)
        logger.info(
            "analysis_accepted",
            extra={
                "analysis_id": record.analysis_id,
                "cv_format": cv_upload.document_format.value,
                "cv_size_bytes": cv_upload.size_bytes,
                "job_source": "file" if job_upload is not None else "text",
                "job_size_bytes": (
                    job_upload.size_bytes if job_upload is not None else _text_bytes(job_text)
                ),
                "language_preference": options.language_preference.value,
                "is_demo": demo_scenario_id is not None,
            },
        )
        return record

    async def run_pipeline(
        self,
        analysis_id: str,
        *,
        cv_upload: ValidatedUpload,
        job_upload: ValidatedUpload | None,
        job_text: str | None,
        options: AnalysisOptions,
    ) -> None:
        """Run :meth:`run_pipeline_sync` off the event loop, one slot at a time.

        The semaphore is held for the whole thread, not just for its scheduling,
        which is what actually bounds CPU contention between concurrent runs.
        """
        async with self._semaphore:
            await asyncio.to_thread(
                self.run_pipeline_sync,
                analysis_id,
                cv_upload=cv_upload,
                job_upload=job_upload,
                job_text=job_text,
                options=options,
            )

    def run_pipeline_sync(
        self,
        analysis_id: str,
        *,
        cv_upload: ValidatedUpload,
        job_upload: ValidatedUpload | None,
        job_text: str | None,
        options: AnalysisOptions,
    ) -> None:
        """Execute every stage and store either a result or a user-safe error.

        This method does not raise for analysis failures: a background task has
        nobody to raise to, so the outcome is always written to the repository.
        Only a missing record — the analysis expired or was deleted before the
        worker started — propagates, because there is then nothing to write to.
        """
        record = self._repository.get(analysis_id)
        deadline = _Deadline(time.monotonic(), float(self._settings.analysis_timeout_seconds))
        embedding_service: EmbeddingService | None = None
        try:
            self._enter(analysis_id, AnalysisStage.EXTRACTING_TEXT, deadline)
            cv_extracted = extract_text(cv_upload, self._settings)
            job_input = self._read_job_input(job_upload, job_text)

            self._enter(analysis_id, AnalysisStage.PARSING_DOCUMENTS, deadline)
            cv = self._cv_parser.parse(
                cv_extracted.text,
                extracted=cv_extracted,
                preference=options.language_preference,
            )
            job = self._parse_job(job_input, options)

            self._enter(analysis_id, AnalysisStage.EXTRACTING_FEATURES, deadline)
            embedding_service = EmbeddingService(self._model_manager.get_backend())
            cv_haystack = self._cv_haystack_keywords(cv)

            self._enter(analysis_id, AnalysisStage.MATCHING, deadline)
            outputs = self._match(cv, job, embedding_service, cv_haystack, options)

            self._enter(analysis_id, AnalysisStage.GENERATING_RECOMMENDATIONS, deadline)
            recommendations = self._recommendations.generate(
                skills=outputs.skills,
                breakdown=outputs.breakdown,
                experience=outputs.experience,
                education=outputs.education,
                keywords=outputs.keywords,
                projects=outputs.projects,
                cv=cv,
                job=job,
            )

            self._enter(analysis_id, AnalysisStage.GENERATING_REPORT, deadline)
            result = self._assemble(
                record=record,
                options=options,
                cv=cv,
                job=job,
                cv_upload=cv_upload,
                cv_extracted=cv_extracted,
                job_input=job_input,
                outputs=outputs,
                recommendations=recommendations,
                duration_ms=int(deadline.elapsed_seconds * 1000),
            )
            self._guard_deadline(AnalysisStage.GENERATING_REPORT, deadline)
            self._repository.set_result(analysis_id, result)
            logger.info(
                "analysis_completed",
                extra={
                    "analysis_id": analysis_id,
                    "overall_score": result.score.overall_score,
                    "overall_confidence": result.score.overall_confidence,
                    "recommendation_count": len(recommendations.items),
                    "duration_ms": int(deadline.elapsed_seconds * 1000),
                },
            )
        except AppError as error:
            self._record_failure(analysis_id, error)
        except Exception:
            # A background task has nobody to propagate to, so the catch is
            # deliberately broad — but it is never silent. The message of an
            # unexpected exception may quote the document, so it goes to the log
            # (which this process controls) and never into the stored,
            # client-visible error detail.
            logger.exception("analysis_pipeline_crashed", extra={"analysis_id": analysis_id})
            self._record_failure(analysis_id, AppError())
        finally:
            if embedding_service is not None:
                embedding_service.clear_cache()

    # ---------------------------------------------------------------- input
    def _require_job_input(self, job_upload: ValidatedUpload | None, job_text: str | None) -> None:
        """Reject a request that carries no posting, or an oversized one."""
        has_text = bool(job_text and job_text.strip())
        if job_upload is None and not has_text:
            raise JobInputRequiredError()
        if has_text and job_text is not None:
            limit = self._settings.max_job_text_chars
            if len(job_text) > limit:
                raise BadRequestError(
                    f"İş ilanı metni en fazla {limit} karakter olabilir.",
                    details={"max_job_text_chars": limit, "received_chars": len(job_text)},
                )

    def _read_job_input(
        self, job_upload: ValidatedUpload | None, job_text: str | None
    ) -> _JobInput:
        """Resolve the posting to one text, preferring the uploaded file.

        A file is richer evidence than a paste — it keeps the original section
        layout — so when both arrive the file wins and the user is told.
        """
        self._require_job_input(job_upload, job_text)
        if job_upload is not None:
            extracted = extract_text(job_upload, self._settings)
            warnings = list(extracted.warnings)
            if job_text and job_text.strip():
                warnings.append(BOTH_JOB_INPUTS_WARNING)
            return _JobInput(
                text=extracted.text,
                file_format=job_upload.document_format,
                size_bytes=job_upload.size_bytes,
                page_count=extracted.page_count,
                character_count=extracted.character_count,
                warnings=tuple(warnings),
            )

        # ``_require_job_input`` guarantees a non-empty text on this branch.
        text = job_text or ""
        return _JobInput(
            text=text,
            file_format=DocumentFormat.TXT,
            size_bytes=_text_bytes(text),
            page_count=None,
            character_count=len(text),
            warnings=(),
        )

    # -------------------------------------------------------------- parsing
    def _parse_job(self, job_input: _JobInput, options: AnalysisOptions) -> ParsedJobDescription:
        """Parse the posting and fold the delivery-level warnings into it.

        ``include_optional_skills=False`` is honoured by dropping the preferred
        requirements *here*, before any matcher sees them: the score calculator
        then reports the preferred component as unavailable and redistributes
        its weight, and no recommendation can reference a skill the user asked
        to leave out.
        """
        job = self._job_parser.parse(job_input.text, preference=options.language_preference)
        warnings = [*job.parse_warnings, *job_input.warnings]
        update: dict[str, object] = {}
        if warnings != job.parse_warnings:
            update["parse_warnings"] = warnings
        if not options.include_optional_skills and job.preferred_skills:
            logger.info(
                "preferred_skills_excluded",
                extra={"preferred_skill_count": len(job.preferred_skills)},
            )
            update["preferred_skills"] = []
        return job.model_copy(update=update) if update else job

    def _cv_haystack_keywords(self, cv: ParsedCV) -> list[str]:
        """Rank the CV's vocabulary for the keyword matcher's containment test.

        The contact block is excluded because that is where the candidate's name
        sits, and a name must never become a term the engine reasons about.
        """
        body = "\n".join(
            section.content
            for section in cv.sections
            if section.section_type is not CVSectionType.CONTACT
        ).strip()
        if not body:
            return list(cv.keywords)
        return self._keyword_extractor.extract(body, cv.language, limit=CV_HAYSTACK_KEYWORD_LIMIT)

    # ------------------------------------------------------------- matching
    def _match(
        self,
        cv: ParsedCV,
        job: ParsedJobDescription,
        embedding_service: EmbeddingService,
        cv_haystack: list[str],
        options: AnalysisOptions,
    ) -> _MatchOutputs:
        """Run the six matchers, score them and narrate the outcome."""
        skills = SkillMatcher(
            embedding_service=embedding_service,
            taxonomy=self._taxonomy,
            settings=self._settings,
        ).match(cv, job)
        semantic = SemanticMatcher(
            embedding_service=embedding_service, settings=self._settings
        ).match(cv, job)
        if not options.include_semantic_details and semantic.top_pairs:
            # The pairs quote CV and posting sentences; the user opted out of
            # seeing them, so they are dropped before the result is stored.
            semantic = semantic.model_copy(update={"top_pairs": []})
        experience = ExperienceMatcher(
            embedding_service=embedding_service, settings=self._settings
        ).match(cv, job)
        education = EducationMatcher(
            embedding_service=embedding_service, settings=self._settings
        ).match(cv, job)
        projects = ProjectMatcher(
            embedding_service=embedding_service, settings=self._settings
        ).match(cv, job)
        keywords = self._keyword_matcher.match(cv, job, cv_haystack)

        breakdown = self._score_calculator.calculate(
            semantic=semantic,
            skills=skills,
            experience=experience,
            education=education,
            keywords=keywords,
            projects=projects,
        )
        explanation = self._explanations.generate(
            breakdown=breakdown,
            skills=skills,
            semantic=semantic,
            experience=experience,
            education=education,
            keywords=keywords,
            projects=projects,
            cv=cv,
            job=job,
        )
        return _MatchOutputs(
            skills=skills,
            semantic=semantic,
            experience=experience,
            education=education,
            keywords=keywords,
            projects=projects,
            breakdown=breakdown,
            explanation=explanation,
        )

    # ------------------------------------------------------------ assembly
    def _assemble(
        self,
        *,
        record: AnalysisRecord,
        options: AnalysisOptions,
        cv: ParsedCV,
        job: ParsedJobDescription,
        cv_upload: ValidatedUpload,
        cv_extracted: ExtractedText,
        job_input: _JobInput,
        outputs: _MatchOutputs,
        recommendations: RecommendationBundle,
        duration_ms: int,
    ) -> AnalysisResult:
        """Build the self-contained result object stored for the client."""
        completed_at = datetime.now(UTC)
        metadata = AnalysisMetadata(
            analysis_id=record.analysis_id,
            created_at=record.created_at,
            completed_at=completed_at,
            duration_ms=duration_ms,
            expires_at=record.expires_at,
            options=options,
            cv_document=DocumentMetadata(
                file_format=cv_upload.document_format,
                size_bytes=cv_upload.size_bytes,
                page_count=cv_extracted.page_count,
                character_count=cv_extracted.character_count,
                detected_language=cv.language,
            ),
            job_document=DocumentMetadata(
                file_format=job_input.file_format,
                size_bytes=job_input.size_bytes,
                page_count=job_input.page_count,
                character_count=job_input.character_count,
                detected_language=job.language,
            ),
            model_info=self._model_info(),
            demo_scenario_id=record.demo_scenario_id,
        )
        return AnalysisResult(
            analysis_id=record.analysis_id,
            metadata=metadata,
            score=outputs.breakdown,
            skills=outputs.skills,
            semantic=outputs.semantic,
            experience=outputs.experience,
            education=outputs.education,
            keywords=outputs.keywords,
            projects=outputs.projects,
            explanation=outputs.explanation,
            recommendations=recommendations,
            cv=cv,
            job=job,
        )

    def _model_info(self) -> ModelInfo:
        """Describe the machinery that produced the numbers.

        ``ModelManager.status()`` exposes the same facts as an untyped mapping
        for the readiness endpoint; the typed accessors are read here so every
        field of :class:`ModelInfo` stays statically checked.
        """
        backend = self._model_manager.get_backend()
        return ModelInfo(
            embedding_backend=backend.kind,
            model_name=backend.model_name,
            embedding_dimension=backend.dimension,
            taxonomy_version=self._taxonomy.version,
            scoring_version=SCORING_VERSION,
            is_degraded=self._model_manager.is_degraded,
            degradation_reason=self._model_manager.degradation_reason,
        )

    # ------------------------------------------------------------- plumbing
    def _enter(self, analysis_id: str, stage: AnalysisStage, deadline: _Deadline) -> None:
        """Publish the stage the pipeline is about to work on, budget allowing."""
        self._guard_deadline(stage, deadline)
        self._repository.set_stage(analysis_id, stage)

    @staticmethod
    def _guard_deadline(stage: AnalysisStage, deadline: _Deadline) -> None:
        """Stop the run when the configured time budget has been spent."""
        if not deadline.is_expired:
            return
        raise AnalysisTimeoutError(
            details={
                "stage": stage.value,
                "elapsed_seconds": round(deadline.elapsed_seconds, 2),
                "limit_seconds": deadline.limit_seconds,
            }
        )

    def _record_failure(self, analysis_id: str, error: AppError) -> None:
        """Store a user-safe failure, tolerating a record that already expired."""
        detail = ErrorDetail(
            code=error.code.value,
            message=error.message,
            details=error.details,
            request_id=get_request_id(),
        )
        try:
            self._repository.set_error(analysis_id, detail)
        except AnalysisNotFoundError:
            logger.warning(
                "analysis_failure_not_recorded",
                extra={"analysis_id": analysis_id, "error_code": error.code.value},
            )
            return
        logger.info(
            "analysis_failed",
            extra={
                "analysis_id": analysis_id,
                "error_code": error.code.value,
                "is_internal": error.code is ErrorCode.INTERNAL_ERROR,
            },
        )


def _text_bytes(value: str | None) -> int:
    """UTF-8 size of a pasted posting, so it is comparable with a file size."""
    return len(value.encode("utf-8")) if value else 0
