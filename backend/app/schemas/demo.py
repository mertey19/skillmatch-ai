"""Schemas for the built-in synthetic demo scenarios."""

from __future__ import annotations

from pydantic import Field

from app.schemas.common import AppModel


class DemoScenario(AppModel):
    """A fully synthetic CV + posting pair used for one-click demos.

    The CV and posting text are fictional; they contain no real person's
    data. The analysis they trigger runs through the *same* pipeline as a
    user upload — nothing about the result is pre-computed.
    """

    id: str
    title_tr: str
    title_en: str
    role: str
    expected_band: str = Field(
        description="Senaryonun tasarım amacı (strong/moderate/weak) — sonuç değil."
    )
    description_tr: str
    description_en: str
    cv_language: str
    job_language: str
    highlights: list[str] = Field(default_factory=list)


class DemoScenarioList(AppModel):
    scenarios: list[DemoScenario]
