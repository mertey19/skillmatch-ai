"""Shared schema primitives."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AppModel(BaseModel):
    """Base model with the project-wide serialisation policy."""

    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=False,
        str_strip_whitespace=True,
        validate_assignment=False,
        extra="forbid",
        # Several domain fields are legitimately named ``model_*`` (the NLP
        # model, not a pydantic model); disable the namespace guard.
        protected_namespaces=(),
    )


class TextSpan(AppModel):
    """A quoted fragment of a source document used as evidence.

    ``text`` is always a short excerpt (never the full document) and is PII
    redacted before it leaves the process.
    """

    text: str = Field(description="Kısa kanıt alıntısı (PII maskelenmiş).")
    start: int | None = Field(default=None, ge=0, description="Karakter başlangıcı.")
    end: int | None = Field(default=None, ge=0, description="Karakter bitişi.")


class ErrorDetail(AppModel):
    code: str = Field(description="Makine tarafından okunabilir hata kodu.")
    message: str = Field(description="Kullanıcıya gösterilebilir hata mesajı.")
    details: dict[str, Any] | None = Field(
        default=None, description="Ek, kişisel veri içermeyen bağlam."
    )
    request_id: str = Field(description="İzlenebilirlik için istek kimliği.")


class ErrorResponse(AppModel):
    """The single error envelope returned by every failing endpoint."""

    error: ErrorDetail


class HealthResponse(AppModel):
    status: str
    app_name: str
    version: str
    environment: str


class ReadinessResponse(AppModel):
    status: str
    embedding_backend: str
    model_name: str
    model_loaded: bool
    taxonomy_skills: int
    active_analyses: int
    detail: str | None = None
