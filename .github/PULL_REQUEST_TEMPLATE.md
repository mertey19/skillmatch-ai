<!--
Thanks for the contribution. Keep the description short but concrete:
what changed, why, and what you actually ran to verify it.
-->

## What and why

<!-- One paragraph. Link the issue: Closes #123 -->

## Type of change

- [ ] Bug fix
- [ ] New feature
- [ ] Refactor (no behaviour change)
- [ ] Documentation
- [ ] Tests
- [ ] CI / tooling

## Verification

State the **real** result of each check. If you did not run one, write "not
run" — an honest gap is more useful than an unverified claim.

| Check | Command | Result |
|---|---|---|
| Backend lint | `cd backend && python -m ruff check .` | |
| Backend format | `cd backend && python -m ruff format --check .` | |
| Backend types | `cd backend && python -m mypy app` | |
| Backend tests | `cd backend && python -m pytest --cov=app` | |
| Frontend lint | `cd frontend && npm run lint` | |
| Frontend types | `cd frontend && npm run typecheck` | |
| Frontend tests | `cd frontend && npm run test` | |
| Frontend build | `cd frontend && npm run build` | |
| E2E | `cd frontend && npm run e2e` | |

## Scoring changes

Only if this PR changes how a score is produced — otherwise delete this section.

- [ ] `docs/scoring.md` updated in the same commit
- [ ] Unit tests added or updated
- [ ] `make evaluate` re-run and the regenerated results committed

Before / after metrics:

| Metric | Before | After |
|---|---|---|
| MAE | | |
| Spearman ρ | | |
| Band accuracy | | |
| Macro-F1 | | |

## Project constraints

- [ ] No fabricated, random or hard-coded scores, metrics or demo results
- [ ] No silent quality degradation — a fallback still reports `is_degraded`
- [ ] No raw document text, filename or PII reaches a log, response, report or
      persistent store
- [ ] No recommendation tells a user to claim a skill they do not have
- [ ] Nothing derived from name, age, gender, nationality, photo or institution
      prestige influences a score

## Screenshots

<!-- For UI changes: before and after, desktop and mobile. -->
