# Google Sign-In 503 Remediation Plan

**Tracking:** [Downstream issue #18](https://github.com/Hopkins-Talent-Group/trade/issues/18)  
**Upstream source:** [vitrixLab/trade#25](https://github.com/vitrixLab/trade/issues/25)  
**Affected production flow:** `https://trade.thekeithhopkins.com/login` → PythonAnywhere API  
**Status:** Investigation required; root cause not yet confirmed  
**Last synthesized:** 2026-12-08

## 1. Objective

Resolve the HTTP 503 returned by Google credential verification, verify the complete Google Identity Services (GIS) popup flow, and provide safe deployment/rollback procedures.

The Google account chooser and challenge request work. The observed failure occurs after the browser posts the credential to `POST /api/v1/auth/google`. The plan deliberately separates the backend 503 from GIS initialization and COOP console warnings until evidence demonstrates a causal relationship.

## 2. Current evidence

### Confirmed observations

- `POST /api/v1/auth/google/challenge` returns HTTP 200 and provides the configured Google Client ID and a nonce.
- The challenge response sets `trade_google_challenge` as HttpOnly, Secure, SameSite=Lax, scoped to `/api/v1/auth`, with a 600-second lifetime.
- CORS allows `https://trade.thekeithhopkins.com` with credentials.
- `POST /api/v1/auth/google` is registered. A GET probe returning 405 is consistent with a POST-only endpoint.
- `GET /api/v1/health` returns 200.
- Production configuration points to `/home/vitrixlab/trade-data/research.sqlite`; read-only inspection found `users`, `workspaces`, `workspace_members`, `account_sessions`, and `google_login_challenges`.
- Production CLI settings report `ENVIRONMENT=production`, `DEBUG=false`, a configured Google Client ID, the expected frontend origin, and the expected SQLite path.
- Browser evidence shows `POST /api/v1/auth/google` returning HTTP 503 and the UI displaying “Google verification is temporarily unavailable.”
- A logged-out `GET /api/v1/auth/session` returning 401 is expected and is not by itself a defect.
- Deployed verifier code maps `PyJWKClientConnectionError` to HTTP 503 and `PyJWTError` to HTTP 401, using `PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=15)`.
- From the PythonAnywhere CLI, curl to Google's JWKS endpoint returned HTTP 200 quickly; PyJWT 2.15.1 `get_jwk_set(refresh=True)` retrieved two keys.
- The inspected CLI virtualenv contains PyJWT 2.15.1 and cryptography 51.0.0. `requests` and `urllib3` were not installed; direct JWKS retrieval nevertheless succeeded.
- A targeted grep of the reported error log found no Google/JWKS/certificate/timeout matches. This is not proof that the worker had no exception or that the correct log was inspected.

### Unconfirmed hypotheses and evidence gaps

- The running PythonAnywhere web worker may use a different interpreter, virtualenv, source checkout, environment, dependency set, or outbound-network path than the CLI.
- A worker-specific or transient JWKS connection failure remains possible. CLI success proves only that retrieval worked in that CLI environment at test time.
- GIS reports repeated `google.accounts.id.initialize()` calls. This is a frontend lifecycle issue to investigate independently unless a causal connection is demonstrated.
- The browser reports COOP / `window.postMessage` warnings. Actual response headers and popup mode must be inspected before changing policy; these warnings are not proven to cause the backend 503.
- A reported request duration of roughly 37.84 seconds warrants profiling but does not establish a timeout cause.
- The PythonAnywhere Web-tab configuration and actual worker traceback have not yet been provided.

## 3. Investigation and implementation phases

### Phase 0 — Establish repository and deployment ownership

1. Inspect this downstream repository's code, deployment configuration, and documentation to determine whether it contains the affected frontend/backend or is only a related research/bootstrap repository.
2. Identify the authoritative source repository and deployed commit for the production application.
3. Do not implement authentication changes in this repository unless the relevant application code is actually present or this repository is explicitly designated as its implementation source.
4. Record repository, branch, commit SHA, deployment target, and responsible runtime for every finding.

**Exit condition:** The codebase and deployment that own the failing endpoint are identified. No speculative code change is made in an unrelated repository.

### Phase 1 — Capture the actual PythonAnywhere worker configuration

Collect, without exposing secrets:

- Web app type and configured Python version.
- Virtualenv path and resolved interpreter.
- WSGI/ASGI entry point and startup configuration.
- Source directory and deployed Git revision.
- Worker reload/restart state and timestamp.
- Actual application error-log path and relevant timestamped traceback.
- Effective non-secret runtime settings: environment mode, frontend origin, database path, and Google client ID presence (not its secret material).

Use the PythonAnywhere Web tab and worker-side diagnostics. Do not infer worker configuration from an interactive Bash shell.

**Exit condition:** Worker configuration and a relevant request-correlated log/trace are captured or a documented explanation states why they are unavailable.

### Phase 2 — Compare CLI and worker environments

From both contexts, compare:

| Dimension | CLI | Actual web worker |
|---|---|---|
| Python executable/version | Record | Record |
| Virtualenv | Record | Record |
| PyJWT version | Record | Record |
| Cryptography version | Record | Record |
| Relevant dependency versions | Record | Record |
| Application source path/revision | Record | Record |
| Effective non-secret settings | Record | Record |
| Database path | Record | Record |
| JWKS reachability/result | Record safely | Record safely |

Run diagnostics inside the actual worker process or through a temporary, access-controlled diagnostic path that is removed after use. Never expose environment dumps, filesystem secrets, tokens, cookies, or credentials in a public endpoint.

**Exit condition:** Any material CLI/worker difference is identified and tested, or differences are ruled out with evidence.

### Phase 3 — Instrument and reproduce verifier behavior

Add narrowly scoped structured diagnostics around:

1. JWKS fetch/key selection.
2. JWT signature and claim decoding.
3. Audience, issuer, expiry, and nonce validation.
4. Challenge-cookie lookup and challenge consumption.
5. Session creation after successful validation.

Log only safe fields such as correlation ID, stage name, exception class, elapsed duration, and a sanitized outcome. Do not log raw ID tokens, OAuth credentials, nonce values, challenge/session cookie values, authorization headers, or secrets.

Reproduce with:
- A valid Google credential from the supported browser flow.
- Invalid signature.
- Wrong audience.
- Wrong issuer.
- Expired token.
- Wrong nonce or missing/expired challenge cookie.
- Controlled JWKS unavailability in a test environment.

Do not use real user tokens in fixtures or logs.

**Exit condition:** The failing stage and exception class are established and each failure category has a deterministic test.

### Phase 4 — Correct backend failure semantics and root cause

- Treat JWKS/network/key-service unavailability as an infrastructure failure (503) with a sanitized diagnostic event.
- Treat invalid signature or invalid token claims (audience, issuer, expiry, nonce) as authentication failure (401).
- Avoid broad exception handling that turns programming errors into misleading authentication responses.
- Verify the behavior of the deployed PyJWT version and its JWKS client in the worker's actual runtime.
- Fix the demonstrated mismatch, connectivity, timeout, dependency, or code-path issue only after evidence identifies it.
- Do not blindly increase timeouts, suppress the 503, install unrelated packages, or alter production OAuth/database secrets without evidence.

**Exit condition:** Root cause is documented, remediation is minimal, and tests prove correct 401/503 mapping.

### Phase 5 — Audit frontend GIS lifecycle and request contract

- Find every `google.accounts.id.initialize()` call site.
- Ensure initialization occurs once per intended page/application lifecycle and is not repeated on renders or remounts.
- Review script injection/loading so multiple script instances do not initialize the same GIS client repeatedly.
- Confirm challenge uses exactly `POST /api/v1/auth/google/challenge`.
- Confirm credential submission uses exactly `POST /api/v1/auth/google`.
- Confirm both requests send credentials (`credentials: "include"` or the equivalent client abstraction).
- Confirm the browser sends the challenge cookie on the credential request. Inspect cookie presence/attributes without copying its value into logs, screenshots, or issue comments.
- Verify challenge expiry, retry, and replay behavior.

**Exit condition:** Browser network inspection confirms the expected route, credential mode, cookie behavior, and single initialization lifecycle.

### Phase 6 — Verify popup and security headers

1. Capture actual production response headers for the login document and relevant API responses.
2. Record COOP and COEP values and the GIS popup/redirect mode.
3. Reproduce the `window.postMessage` warning in the supported sign-in flow.
4. Determine whether the warning prevents popup communication or is benign.
5. Change COOP to a compatible policy such as `same-origin-allow-popups` only if the chosen GIS flow requires it and a controlled test confirms the fix.
6. Check that any header change does not weaken unrelated isolation/security requirements.

**Exit condition:** Supported popup flow completes without relevant messaging errors, or the warning is shown to be non-blocking and documented.

### Phase 7 — Tests, deployment, and rollback

Add or update tests, where the owning repository's test infrastructure permits:

- JWKS connection failure → 503.
- Invalid JWT/signature/claims → 401.
- Audience, issuer, expiry, and nonce validation.
- Challenge-cookie presence, scope, expiry, and consumption.
- Successful session creation and secure HttpOnly cookie attributes.
- No sensitive values in emitted diagnostics.
- GIS initialization is not repeated.
- Frontend requests use the correct routes and include credentials.

Before deployment:
- Record current deployed commit and configuration state.
- Run backend and frontend test suites and relevant lint/type checks.
- Deploy to a controlled/staging environment first when available.
- Verify the full browser flow and inspect sanitized worker logs.
- Deploy the minimal fix and reload the correct PythonAnywhere application only after approval.
- Keep a tested rollback commit/configuration and clear rollback trigger.

Rollback if valid sign-in regresses, invalid credentials are accepted, sensitive values appear in logs, or unrelated application behavior is affected. Restore the previous application revision/configuration and verify health and the prior authentication behavior.

## 4. Findings carried forward from PR #24 review

The PR #24 review identified a specific Google-authentication test-coverage gap that this plan must close. The PR adds an endpoint authorization inventory and tests that compare it with OpenAPI and enforce researcher-role access. Those tests do **not** exercise the Google credential-verification implementation.

Accordingly:

- Do not treat PR #24's reported backend test totals, or a passing authorization-matrix test, as evidence that Google Sign-In works or that the production 503 is fixed.
- Preserve the documented route contract: `POST /api/v1/auth/google/challenge` may be public when Google sign-in is configured; `POST /api/v1/auth/google` must validate both the Google ID token and its matching one-time challenge.
- Add focused backend tests for valid and invalid ID tokens; signature, audience, issuer, expiry, and nonce validation; missing, expired, and replayed challenge cookies; and successful session creation.
- Assert failure classification: JWKS/network/key-service unavailability produces a sanitized 503; invalid credentials or claims produce 401. Unexpected programming errors must not be silently relabelled as authentication failures.
- Test cookie attributes and challenge consumption, and verify diagnostics never contain ID tokens, cookies, nonce values, authorization headers, or secrets.
- Keep production-worker verification separate from CLI diagnostics. A successful CLI JWKS request does not establish that the running web worker uses the same interpreter, virtualenv, dependencies, source revision, settings, or network path.

The broader PR #24 findings about development-auth opt-in, VWAP semantics, and fixture provenance are separate work items. They should be tracked and fixed in their owning code/docs, but they are not evidence for or causes of the Google 503 unless a reproducible link is established.

**Exit condition:** Dedicated Google-auth tests pass in the owning backend repository, and the deployed worker completes a verified browser sign-in with request-correlated, sanitized logs. Until then, the root cause and production fix remain unconfirmed.

## 5. Production acceptance checklist

- [ ] Challenge endpoint returns 200 and sets the expected secure HttpOnly challenge cookie.
- [ ] Browser posts credential to the correct verification endpoint with credentials and challenge cookie.
- [ ] Valid ID token passes signature, audience, issuer, expiry, and nonce validation.
- [ ] Successful login creates a server-side session and sets the expected secure HttpOnly session cookie.
- [ ] Authenticated `/api/v1/auth/session` returns the account; unauthenticated/expired sessions return 401.
- [ ] Invalid, expired, wrong-audience, and wrong-nonce credentials fail safely with 401.
- [ ] JWKS unavailability returns a diagnosable 503.
- [ ] Logs contain no credentials, tokens, cookies, nonce values, or secrets.
- [ ] GIS initialization warning is eliminated or its lifecycle is documented.
- [ ] Supported popup flow works without relevant COOP messaging errors.
- [ ] Automated tests cover verifier mapping, nonce/cookie handling, and frontend initialization where feasible.
- [ ] Deployment verification and rollback steps are recorded.

## 6. Operational safety constraints

- Read production configuration and database state without mutation during diagnosis.
- Do not paste secrets, ID tokens, authorization headers, cookies, nonce values, or full environment dumps into terminal transcripts, issue comments, or documentation.
- Redact user identifiers and other sensitive values from logs and screenshots.
- Do not change production OAuth credentials, database contents, package installation, or worker configuration as an exploratory step.
- Do not interpret a healthy health endpoint or successful CLI JWKS request as proof that the worker's credential-verification path is healthy.
- Keep frontend GIS/popup warnings separate from the backend 503 unless a reproducible causal chain is established.

## 7. Evidence and change log

Update this section as work proceeds. Every new finding should include timestamp/timezone, environment (CLI/worker/browser), application revision, exact operation, sanitized result, and whether it is confirmed or a hypothesis.

| Date (UTC) | Environment | Finding/change | Status |
|---|---|---|---|
| 2026-12-08 | Production browser/API and PythonAnywhere CLI | Challenge succeeds; credential verification returns 503; CLI JWKS retrieval succeeds; worker traceback/configuration still missing | Investigation baseline |

## 8. References

- [Upstream implementation issue #25](https://github.com/vitrixLab/trade/issues/25)
- [Downstream tracking issue #18](https://github.com/Hopkins-Talent-Group/trade/issues/18)
- [Google Identity Services documentation](https://developers.google.com/identity/gsi/web)
- [PyJWT documentation](https://pyjwt.readthedocs.io/)
- [PythonAnywhere help documentation](https://help.pythonanywhere.com/)
