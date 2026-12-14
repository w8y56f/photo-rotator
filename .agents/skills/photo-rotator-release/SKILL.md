---
name: photo-rotator-release
description: Prepare, package and publish Photo Rotator, including versionCode checks, update metadata and repair builds in an existing GitHub Release.
---

# Photo Rotator release

Use only in this project. `app/build.gradle.kts` is the version source. Read this skill before any release operation. Use `python3 scripts/release.py --help` for the helper entry point.

## Version policy

- `versionName` is the public version. `versionCode` is the monotonically increasing published build number. Ordinary debugging/builds never change it.
- For a new publication run `python3 scripts/release.py prepare` before committing/building. It queries every GitHub Release (including drafts), reads update metadata, legacy release-note versionCode, or the historical APK, and keeps an already prepared code greater than the historical maximum; otherwise it increments the maximum of local/published codes. If history cannot be read, stop; never guess a number. Retry an identical already published artifact without running prepare again.
- The helper updates both README version lines. Review the diff. A same-version repair keeps versionName unchanged but MUST increase versionCode. Do not derive code from the version string or tag.
- Tag remains exactly `<versionName>` without a `v` prefix. Initial publication creates an annotated tag at its build commit. Repairs reuse the original tag and Release; never move, delete or force-push tags. For repairs the original tag identifies the initial source, while metadata, release notes and the APK commit identify the current build.

## Prepare and build

1. Inspect branch, `git status --short --branch`, origin, local/remote tags and releases. Confirm origin is `w8y56f/photo-rotator` (the helper deliberately targets that repository). Inspect the target Release's immutable/draft/prerelease status before preparing replacement assets. Stop if immutable; explain that same-Release replacement is unavailable. Do not change immutability settings.
2. Finish release changes, run prepare and review the exact version/document changes. If there are uncommitted changes, summarize exact files and proposed commit and ask for confirmation before committing or packaging. Existing explicit approval for these same changes satisfies this requirement. Stage only approved files. Ignore unrelated untracked files; never package uncommitted source changes.
3. Capture clean HEAD and build with `./gradlew :app:assembleDebug --console=plain`. This project has no production release signing configuration. It uses the Android debug key; do not describe it as production signed. For production signing, a private keystore and credentials must first be configured securely; never create or commit credentials/keystores.
4. Run `python3 scripts/release.py metadata`. It checks package/version, generated clean BuildConfig commit, signature and APK digest, then preserves app-debug.apk and creates:
   - `app/build/outputs/apk/debug/photo-rotator-<versionName>-build.<versionCode>.apk`
   - `app/build/outputs/apk/debug/update.json`
   The metadata fields are versionCode, versionName, minSdk, apkName, sha256 and full commit. They must describe the actual APK. A helper failure blocks release.
5. Verify the APK's embedded commit and version in a device/emulator smoke test, and that HEAD/tree have not changed. Record size and SHA-256. APK and generated metadata stay in ignored build output, never commit them.

## Publish only when requested

A release request authorizes pushing its approved commit and publishing assets; package-only or tag-only requests do not authorize Release publication.

1. Push the captured build commit on the intended branch to origin. For a new version create and push an annotated `<versionName>` tag at that commit. For a repair verify local and remote existing tags agree and leave them unchanged. Confirm the current build commit is on the remote intended branch. A tag/Release mismatch or push failure requires reporting actual state; do not force changes.
2. Prepare release notes in the ignored build directory describing user-facing changes. Run `python3 scripts/release.py publish --notes <notesPath>`. The helper checks historical codes, same-code retry identity and previous APK certificate; signature mismatch blocks replacement. Preserve the signing key used for previously distributed APKs.
3. For initial publication the helper creates a draft, uploads APK then metadata, and publishes it as Latest. For repair publication it uploads the new uniquely named APK first, replaces update.json last, updates notes and marks the Release Latest. It verifies remote metadata and attachment presence before deleting obsolete APK assets. Do not delete the old APK before replacing metadata. GitHub asset replacement is not atomic; an interruption may briefly leave metadata unavailable, so retry the same prepared artifact without incrementing again. Do not allow concurrent releases.
4. Verify the remote unchanged tag, release visibility, latest status, downloaded APK SHA-256, and update.json. Smoke-test the app against the published metadata when possible. If publishing fails, report the exact completed stage and preserve the old APK where still present; never claim success from an upload alone.
5. Report Release URL, public version/build, current build commit, original tag commit for repairs, APK path, signature type and checksum. Change repository visibility only on explicit request and verify it afterward.

## Update behavior and checks

The app reads latest stable Release metadata and compares only versionCode. It checks manually from About or automatically on foreground entry once per 24 hours, with silent automatic errors. Skip applies to a build number, not versionName. Same-name repairs remain discoverable. Browser download and user-confirmed installation are used; there is no forced upgrade or background scheduler.

Before release validate same-name/higher-code discovery, equal/lower code, skipped code/manual override, network/API failures and minSdk incompatibility. Existing app versions without this feature require one manual installation first.
