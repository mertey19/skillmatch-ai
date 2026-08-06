# Security Policy

## Supported versions

This project is pre-1.0. Only the latest commit on `main` receives security
fixes.

| Version | Supported |
|---|---|
| `main` | ✅ |
| tagged releases below the latest | ❌ (upgrade to `main`) |

## Reporting a vulnerability

**Please do not open a public issue for a security problem.**

Use GitHub's private reporting instead:
[Report a vulnerability](https://github.com/mertey19/skillmatch-ai/security/advisories/new).

Include:

- the affected component (`backend/app/privacy`, an API endpoint, the nginx
  config, a Docker image, a dependency, …)
- reproduction steps or a proof of concept
- what an attacker gains
- the commit SHA you tested

Expect an acknowledgement within **7 days** and an assessment within **14 days**.
This is a personal open-source project maintained in spare time; there is no
paid bug bounty, but every valid report is credited in the release notes unless
you ask otherwise.

## Threat model

SkillMatch AI accepts **untrusted binary uploads** (PDF, DOCX) and untrusted
text from anonymous users, then parses them with third-party libraries. That is
the primary attack surface.

### What is in scope

- File-parsing vulnerabilities: malicious PDF/DOCX reaching PyMuPDF, pypdf or
  python-docx in a way the validator should have blocked
- Bypassing `app/privacy/file_validator.py` — magic-byte checks, size limits,
  zip-slip, zip-bomb, path traversal in filenames
- Any path that causes raw document text, a filename or PII to appear in a log,
  an API response, a report or persistent storage
- Reading or deleting another user's analysis by guessing or manipulating an
  `analysis_id`
- SSRF, command injection or arbitrary file read/write through any endpoint
- Container escape or privilege escalation from the shipped Docker images
- CORS, security header or CSP misconfiguration that enables a real attack
- Denial of service that a single request can trigger (parser hangs,
  quadratic-blowup regex, unbounded memory)

### What is out of scope

- Missing rate limiting on a self-hosted deployment. The application ships
  without it by design; deployments are expected to sit behind a gateway that
  provides it. A *specific* endpoint that is disproportionately expensive is in
  scope.
- The scoring engine producing a "wrong" score. That is a modelling issue —
  open a normal issue.
- Vulnerabilities requiring an attacker who already has shell access to the
  host.
- Dependency CVEs with no exploitable path in this codebase. Report them as a
  normal issue with the upgrade path.
- Self-XSS, clickjacking on pages with no state-changing action, or missing
  headers with no demonstrated impact.

## Security properties this project intends to hold

If you can break any of these, it is a valid report:

1. An uploaded file is deleted from disk before the request finishes, including
   when parsing raises.
2. No log line ever contains document text, a candidate name, e-mail, phone
   number or evidence excerpt. Enforced by `assert_no_document_text()` and a
   unit test.
3. `ParsedCV` and `AnalysisResult` carry no raw document text — a type-level
   guarantee, not a runtime filter.
4. A file whose bytes do not match its extension is rejected before any parser
   touches it.
5. A DOCX archive containing a path that escapes the archive, or with an absurd
   compression ratio, is rejected.
6. Analysis results are purged after their TTL (default 30 minutes) and can be
   deleted immediately by the client.
7. Wildcard CORS is rejected at startup — the application will not boot with
   `CORS_ORIGINS=*`.
8. API error responses never contain a stack trace, a file path or a fragment of
   the uploaded document.
9. Containers run as a non-root user with `no-new-privileges`.

## Hardening notes for operators

- Set `CORS_ORIGINS` to your exact frontend origin. Never `*`.
- Set `TRUSTED_HOSTS` to your real hostnames in production.
- Put a rate limiter and a request-size limit in front of `POST /api/v1/analyses`.
- Terminate TLS at your proxy; the app expects `--proxy-headers`.
- Keep `REDACT_PII_IN_REPORTS=true` (the default).
- Mount the model cache as a volume so the container filesystem can stay
  read-only apart from `/tmp`.
- The in-memory analysis store is per-process. Do not run multiple workers
  behind a round-robin load balancer without first moving the repository layer
  to a shared store, or clients will get sporadic 404s.
