# Contributing to SkillMatch AI

Thanks for considering a contribution. This document describes how to get a
development environment running, what the code has to satisfy, and how changes
are reviewed.

## Table of contents

- [Ground rules](#ground-rules)
- [Development setup](#development-setup)
- [The checks your PR must pass](#the-checks-your-pr-must-pass)
- [Coding standards](#coding-standards)
- [Changing the scoring engine](#changing-the-scoring-engine)
- [Extending the skill taxonomy](#extending-the-skill-taxonomy)
- [Commit and PR conventions](#commit-and-pr-conventions)
- [Reporting bugs](#reporting-bugs)

## Ground rules

Three constraints are non-negotiable, because they are the reason this project
exists rather than being another CV keyword counter:

1. **No fabricated numbers.** Every score, metric and percentage must be derived
   from real input. No random values, no hard-coded demo results, no
   hand-written entries in `evaluation/results/`.
2. **No silent quality degradation.** If the transformer model is unavailable
   the engine falls back to the lexical backend — and says so through
   `model_info.is_degraded`. Never remove or bypass that signal.
3. **No user data leaves the process.** Raw document text must never reach a
   log, an API response, a report or persistent storage. `ParsedCV` and
   `AnalysisResult` have no raw-text field by design; keep it that way.

Two ethical constraints follow from the same reasoning:

- A recommendation must never tell a user to claim a skill they do not have.
  For a missing required skill the wording is about *learning it and then
  evidencing it in a real project*.
- Nothing derived from name, age, gender, nationality, photo, marital status or
  institution prestige may influence a score.

## Development setup

Requirements: **Python 3.12+**, **Node.js 20+**. Docker is optional but
recommended for verifying the full stack.

```bash
git clone https://github.com/mertey19/skillmatch-ai.git
cd skillmatch-ai
make install
```

The transformer stack is optional. Without it everything still runs on the
deterministic lexical backend, which is also what CI uses:

```bash
make install-ml                       # torch + sentence-transformers (~2 GB)
cd backend && python scripts/download_models.py
```

Run the two dev servers in separate terminals:

```bash
make backend
```

```bash
make frontend
```

To work without the model at all:

```bash
export ENABLE_TRANSFORMER_EMBEDDINGS=false
```

## The checks your PR must pass

CI runs these; run them locally first.

```bash
make lint
```

```bash
make typecheck
```

```bash
make test
```

Individually:

| Area | Command | Requirement |
|---|---|---|
| Backend lint | `cd backend && python -m ruff check .` | zero findings |
| Backend format | `cd backend && python -m ruff format --check .` | zero diffs |
| Backend types | `cd backend && python -m mypy app` | strict mode, zero errors |
| Backend tests | `cd backend && python -m pytest --cov=app` | all pass, coverage ≥ 80% |
| Frontend lint | `cd frontend && npm run lint` | zero errors |
| Frontend types | `cd frontend && npm run typecheck` | zero errors |
| Frontend tests | `cd frontend && npm run test` | all pass |
| Frontend build | `cd frontend && npm run build` | succeeds |
| E2E | `cd frontend && npm run e2e` | needs a running stack |

## Coding standards

### Python

- `from __future__ import annotations` at the top of every module.
- Full type annotations; `mypy --strict` must pass. Avoid `Any`.
- Never `except Exception: pass`. Catch narrowly, or log and re-raise a domain
  exception from `app.core.exceptions`.
- No `print()` — use `app.core.logging.get_logger`.
- Prefer `pathlib` over `os.path`.
- Tunables (weights, thresholds, limits) live in `app/core/config.py`, never
  scattered as literals.
- Docstrings explain *why*, not what the function name already says.
- Code and comments in English; user-facing strings in Turkish.

### TypeScript / React

- Strict mode, no `any`, `import type` for type-only imports.
- Use the `@/` path alias; never `../../`.
- No business logic in components — labels and formatting come from
  `@/lib/formatters` and `@/lib/constants`. Never recompute a score in the UI.
- No `dangerouslySetInnerHTML`. Never persist CV content to `localStorage`.
- Accessibility is part of the definition of done: semantic landmarks, labelled
  controls, `aria-*` on custom widgets, and colour is never the only signal.
- Keep page components small. If a page grows past ~300 lines, extract sections
  into `src/components/<area>/`.

### Layering

- `app/api/routes/*` contains no NLP, parsing or scoring logic; routes call
  `AnalysisService` and translate exceptions.
- The domain layer must not import `fastapi`.

## Changing the scoring engine

Scoring is the part of this project most likely to be judged by a reader, so it
carries extra requirements. A PR that changes scoring behaviour must:

1. Update [`docs/scoring.md`](docs/scoring.md) in the same commit — the document
   is the specification, not an afterthought.
2. Update or add unit tests in `backend/tests/unit/`.
3. Re-run the evaluation and commit the regenerated results:
   ```bash
   make evaluate
   ```
4. Report the before/after metrics in the PR description. A change that lowers
   MAE while lowering Spearman ρ is a trade-off that needs to be argued, not
   hidden.

Weights must always sum to 1.0 — the application refuses to start otherwise, and
`test_score_calculator.py` asserts it.

Do **not** tune weights, thresholds or calibration anchors to make a test pass.

## Extending the skill taxonomy

The taxonomy lives in JSON so it can be reviewed as data:

- `backend/app/data/skill_taxonomy.json` — canonical skills, categories, aliases
- `backend/app/data/skill_aliases.json` — supplementary aliases, ambiguity rules,
  negative contexts

When adding a skill:

- Use the canonical spelling the industry uses (`Node.js`, not `NodeJS`).
- The `category` must be an existing `SkillCategory` enum value.
- Add realistic aliases, including Turkish forms where they exist.
- If the surface form is short (≤ 2 characters) or ambiguous in ordinary prose,
  add an `ambiguous_terms` rule with the context markers required to accept it —
  see how `CV`, `R`, `C` and `Go` are handled.
- Add a test in `backend/tests/unit/test_taxonomy.py` or
  `test_skill_extractor.py` proving the new entry resolves and does not create a
  false positive.

`evaluation/README.md` lists the skills the current taxonomy is known to be
missing; those are good first contributions.

## Commit and PR conventions

- Conventional-commit prefixes: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`,
  `chore:`, `perf:`, `ci:`.
- Keep commits small and self-contained; one logical change per commit.
- Branch from `main`, name the branch after the change
  (`feat/english-interface`, `fix/date-parser-overlap`).
- Open an issue before starting anything substantial, so the approach can be
  discussed before the code exists.
- The PR description should state what changed, why, and what you ran to verify
  it. If you did not run a check, say so — an honest gap is more useful than an
  unverified claim.
- If an AI assistant contributed to the change, keep the `Co-Authored-By`
  trailer. Transparency about tooling is preferred over hiding it.

## Reporting bugs

Open an issue with the template and include:

- what you did, what you expected, what happened
- the error `code` and `request_id` from the API response, if there was one
- whether `model_info.is_degraded` was `true`
- the document type (PDF/DOCX), language and rough size

**Never attach a real CV.** Reproduce the problem with a synthetic document and
attach that instead; if you cannot, describe the structure (which sections
exist, how dates are written) rather than sharing personal data.
