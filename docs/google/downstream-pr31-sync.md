# Downstream synchronization: upstream PR #31

**Date:** 2026-12-09  
**Downstream tracker:** [Issue #18](https://github.com/Hopkins-Talent-Group/trade/issues/18)  
**Upstream implementation:** [vitrixLab/trade PR #31](https://github.com/vitrixLab/trade/pull/31)  
**Upstream backend prerequisite:** [vitrixLab/trade PR #24](https://github.com/vitrixLab/trade/pull/24)

## Purpose

Record and review the downstream impact of upstream PR #31. This is an intentional documentation/coordination sync, not a claim that the downstream repository contains or deploys the upstream SaaS authentication application.

## Upstream PR #31 scope

PR #31 is built on the PR #24 authentication-hardening branch and includes:

- Account UI language distinguishing a connected Google identity with first-time setup outstanding from an active workspace.
- Playwright assertions for the first-time onboarding state.
- A CI packaging job intended to publish a PythonAnywhere backend ZIP and SHA-256 checksum after backend tests pass.

The PR #31 source branch targets the PR #24 integration branch, not upstream `main`. Its dependency and merge order must be preserved: PR #24 first, then PR #31 (or an equivalent reviewed rebase after PR #24 lands).

## Downstream repository applicability

The current downstream `main` tree is a research/trading-engine bootstrap: it contains the C++ foundation, market-data/API components and research documentation. It does not contain the upstream Next.js account page, Google sign-in components, Google authentication endpoints, or the PythonAnywhere SaaS deployment layout.

Therefore, copying the upstream account UI or backend authentication files into this repository would introduce an unrelated application surface and would not fix the deployed SaaS application. The implementation remains upstream-owned.

This PR synchronizes the design decision, dependency, release-artifact expectation and verification gates so downstream work does not drift or falsely claim parity.

## Required downstream coordination

1. Keep [issue #18](https://github.com/Hopkins-Talent-Group/trade/issues/18) as the downstream tracker for the production Google verification 503 evidence and acceptance criteria.
2. Track upstream PR #24 and PR #31 as the authoritative implementation changes.
3. Do not treat PR #31's ZIP as deployable until its CI package job succeeds, the artifact and checksum are available, and the archive is inspected against the PythonAnywhere deployment procedure.
4. Do not deploy, reload a production worker, change OAuth settings, or alter production data as part of this sync.
5. After upstream PR #24 and #31 merge, update this note with their final merge commits, artifact checksum, and any required downstream release action.

## Acceptance / non-claims

- [x] Downstream repository ownership and code layout inspected.
- [x] Upstream PR #31 and its PR #24 dependency recorded.
- [x] Decision documented not to duplicate upstream SaaS auth code in this bootstrap repository.
- [ ] Upstream PR #24 merged and its final commit recorded.
- [ ] Upstream PR #31 merged and its final commit recorded.
- [ ] CI backend ZIP artifact and SHA-256 independently verified.
- [ ] Production worker-side verification evidence and end-to-end login/session acceptance recorded in issue #18.

This PR does not resolve or close the production 503 investigation and does not claim production authentication is fixed.
