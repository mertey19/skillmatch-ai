# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned

- English interface (see the roadmap in the README)
- OCR support for scanned PDFs
- Redis-backed analysis repository for multi-worker deployments

## [0.1.0] — 2026-08-06

First public release.

### Added

**Matching engine**

- Seven weighted sub-scores — semantic fit, required skills, preferred skills,
  experience, education, keyword coverage, project relevance — with weights
  validated to sum to 1.0 at startup.
- Weight redistribution for components with no data, so a posting that states no
  education requirement does not cost the candidate points.
- Six-technique skill matching cascade (exact → normalized → alias → token →
  fuzzy → semantic) with a confidence ceiling per technique.
- Empirically calibrated semantic scoring: raw cosine is mapped through
  measured anchors (0.15 / 0.78) instead of being shown as a percentage.
- Experience calculation that merges overlapping date ranges once and keeps
  internships separate; returns `undetermined` rather than claiming "0 years"
  when no reliable range can be parsed.
- Education matching driven only by the posting's stated requirement —
  institution name and prestige are never read.
- Evidence-backed explanations: top contributors, top detractors,
  low-confidence areas and data-quality notes, all derived from the numbers.
- Recommendation engine that never suggests claiming an absent skill.

**NLP**

- Three-tier embedding layer: `sentence-transformers` →
  `transformers` mean pooling → deterministic lexical fallback, selected once
  per process and reported through `model_info.is_degraded`.
- 199-entry canonical skill taxonomy in JSON with aliases, plus context rules
  that stop short, ambiguous tokens (`CV`, `R`, `C`, `Go`, `AI`, `ML`) from
  producing false positives.
- Turkish/English language detection, section detection for both languages,
  and a date parser covering the common Turkish and English range formats.

**API**

- `POST /analyses`, `GET /analyses/{id}/status`, `GET /analyses/{id}`,
  `DELETE /analyses/{id}`, demo-scenario endpoints, JSON and PDF report
  endpoints, `/health` and `/readiness`.
- Consistent error envelope with a stable `code` and a `request_id`; no
  traceback ever reaches the client.
- Background pipeline with real stage reporting — the client's progress bar is
  derived from the executing stage, never from a timer.

**Frontend**

- Eight pages with route-based code splitting: landing, analysis, progress,
  results, comparison, recommendations, methodology, 404.
- Six data visualisations bound to the real analysis output.
- Drag-and-drop upload with client-side validation mirroring the server.
- Accessible by construction: semantic landmarks, labelled controls, visible
  focus, colour never the only signal.

**Privacy and security**

- PII masking before parsing; personal attributes never reach a sub-score.
- No raw-text field in `ParsedCV` / `AnalysisResult` — a type-level guarantee.
- File-signature validation, zip-slip and zip-bomb guards, filename
  sanitisation, size limits.
- Temporary files deleted in a `finally` block; results purged after a TTL.
- Structured logging that cannot carry document text, enforced by a unit test.
- Wildcard CORS rejected at startup; security headers on every response.

**Quality**

- 912 backend tests, 95% coverage; Ruff and `mypy --strict` clean.
- 58 frontend component tests; ESLint and `tsc` clean.
- 14 Playwright end-to-end scenarios (desktop and mobile) against the full
  Dockerised stack, run in CI.
- Regression tests for environment parsing, added after CI caught that the
  application could not boot with the `CORS_ORIGINS` value its own
  `docker-compose.yml` sets.
- 32-pair labelled synthetic evaluation dataset and a script that computes MAE,
  Spearman ρ, accuracy, macro-F1, a confusion matrix, the score distribution and
  skill-extraction precision/recall. With the transformer backend: MAE 8.50,
  ρ 0.9344, band accuracy 81.2%, macro-F1 0.8130, skill-extraction F1 0.960.

**DevOps**

- Multi-stage Docker builds for both services, non-root users, healthchecks.
- Docker Compose stack with an nginx-served frontend proxying to the backend.
- GitHub Actions pipeline: backend, frontend, Docker build and end-to-end jobs.

### Known limitations

Documented in the README and `evaluation/README.md`: no OCR, Turkish/English
only, synthetic evaluation data, empty experience/education lists on
heading-less CVs, in-memory storage, and a Turkish-only interface.

[Unreleased]: https://github.com/mertey19/skillmatch-ai/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/mertey19/skillmatch-ai/releases/tag/v0.1.0
