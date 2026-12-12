# Release checklist

What a release goes through, from `dev` to production. Branch model: feature branches → `dev`;
a release branch `release/vX.Y.Z` off `dev` → PR to `dev`; then a separate `dev` → `master` PR,
tagged `vX.Y.Z` (archive/BRANCH_SPLIT_REVIEW.md §4.1). The release branch is never opened
against `master`. How the deploy itself
runs (when, backup, deploy, smoke test, rollback, and each release's own steps) is
[DEPLOY_RUNBOOK.md](DEPLOY_RUNBOOK.md).

A release is the **backend and the console** (the console's image ships with the backend). The
**Android operator app** is released on its own schedule over the air (§5); it keeps working
across backend releases as long as its contract holds. The frozen v1 Flutter app is never part
of a release (KNOWN_LIMITATIONS #8).

## 1. Prepare (release branch off `dev`)

- [ ] `TODO.md` §1 reviewed: what this release carries, and what waits for after it.
- [ ] **Versions are already bumped**, each with the first change after the last release
      (CLAUDE.md; the CI job `versions` fails otherwise): the backend in `backend/pyproject.toml`
      (and `uv.lock`: `uv sync --locked` fails on a stale one), the console in
      `frontend/admin-web/package.json`, the Android app in `gradle.properties`. Check that the
      backend's is right for what the release carries (SemVer: a breaking change or a new
      marketplace is a major); if not, raise it here. **The release's tag is the backend
      version.** Nothing else bumps a version in the release branch.
- [ ] New migrations since the last tag reviewed by hand: schema-qualified, with a working
      `downgrade()`. List them, each with its down revision.
- [ ] A section for this release in [DEPLOY_RUNBOOK.md](DEPLOY_RUNBOOK.md) §4: migrations and
      the rollback revision, `.env` or secret changes, scripts to run, extra smoke tests, and
      whether anyone logs in again. Write "none" where nothing applies.
- [ ] Release notes: anything operators or admins notice (relogin, new console pages, an app
      update to install).
- [ ] Docs up to date: API.md, OPERATIONS.md, KNOWN_LIMITATIONS.md, SYSTEM_REFERENCE.md.
- [ ] The release branch merged into `dev` by its own PR (never straight to `master`).

## 2. Release PR (`dev` → `master`)

- [ ] CI green: `ci-ok` (versions bumped, backend with contract v1 and PostgreSQL, migration gate,
      `android (client-android)`, `admin-web (Vue console)`, workflow lint). The release PR
      changes many areas, so every job runs. The Flutter jobs are not part of `ci-ok` (v1 apps,
      CI_HARDENING_DELTA CQ4).
- [ ] **Contract v1 sign-off.** `backend/tests/contracts/client_v1.json` is unchanged, or every
      change is additive and explained in the PR. WS frames still carry `data` as a list of
      objects, and the WS handshake still rejects with 403.
- [ ] Contract v2 (`client_v2.json`) only grew: no removed or changed operation the app in the
      field calls.
- [ ] The PR description has the release notes and links the DEPLOY_RUNBOOK section.

## 3. Tag (maintainer, after the merge)

The tag marks a **stable release**: only the merge commit of the `dev` → `master` release PR
gets one, and its name is the backend version on `master`. The versions themselves were bumped
on `dev` with the changes, so the tag only records what went live.

```bash
git checkout master && git pull
grep '^version' backend/pyproject.toml          # version = "X.Y.Z"
git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z
```

## 4. Deploy

- [ ] Planned **outside operating hours** (DEPLOY_RUNBOOK §1); during operations only for an
      urgent fix.
- [ ] Window run as DEPLOY_RUNBOOK §2, plus this release's section in §4.
- [ ] Smoke test passed. If not: rollback (DEPLOY_RUNBOOK §3).

## 5. Operator app releases

The Android app (`frontend/client-android`) is published to the server and updates itself
(OPERATIONS "Publishing a client release"). Publish it **after** the backend it needs is
deployed, and never in the same window as another rollout.

- [ ] `frontend/client-android/gradle.properties`: `oc.versionCode` raised by 1 (never reused),
      `oc.versionName` bumped. The tracker rows of the Android tasks it ships say
      "(build N / x.y.z)".
- [ ] Release build signed with the release key (`frontend/client-android/README.md` "Release
      signing").
- [ ] Signature checked against the fingerprint below:
      `apksigner verify --print-certs app-release.apk`, the `Signer #1 certificate SHA-256
      digest` line. A mismatch means the wrong key: do not publish.
- [ ] Published with `scripts.publish_client_release`: dry run, then `--confirm`. Decide
      `--min-supported`: raise it only when older builds must stop working (they get 426).
- [ ] One device updated and checked before the others pick it up.

### Signing key

The release key is permanent (archive/V2_SPEC.md §12.1). It was generated and backed up as in
V2_SPEC §12.2–12.3. Its SHA-256 certificate fingerprint is public:

- Release key (alias `orderchecker`, generated 2026-11-22): `SHA256: 95:46:2A:5E:71:9C:66:95:13:E1:48:6C:44:4E:B0:9D:79:8D:42:89:C6:CB:41:B8:49:40:FF:33:76:BE:53:FA`

## 6. After the release

- [ ] Tracker rows (`docs/IMPLEMENTATION_PLAN.md` §2) and `TODO.md` updated: what shipped, and
      the acceptance checks that can run now (TODO.md §3, "On the server"). Tasks that are now
      done move to the dated plan archive (plan §1.4).
- [ ] Old APK files deleted from `data/releases/client` once no device runs them (OPERATIONS).
