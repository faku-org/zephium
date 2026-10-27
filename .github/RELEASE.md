# Releasing Zephium

Pushing a `v*` tag runs [`release.yml`](workflows/release.yml). It builds and
verifies macOS (Apple Silicon) and Windows (x64), then creates a **draft**
GitHub release. Nothing is public until a maintainer publishes the draft.

## One-time setup

### Secrets

Add these under **Settings → Secrets and variables → Actions** as repository
secrets. The release gate fails with the names of any that are missing.

| Secret | Value |
| --- | --- |
| `APPLE_CERTIFICATE` | Base64 of the Developer ID Application `.p12` (`base64 -i cert.p12`) |
| `APPLE_CERTIFICATE_PASSWORD` | The `.p12` export password |
| `APPLE_SIGNING_IDENTITY` | `Developer ID Application: <Name> (<TEAMID>)` |
| `APPLE_TEAM_ID` | The 10-character team ID; the workflow checks the app is signed by it |
| `APPLE_API_ISSUER` | App Store Connect API issuer ID (Users and Access → Integrations → Keys) |
| `APPLE_API_KEY` | That API key's key ID |
| `APPLE_API_KEY_PATH` | The **contents** of `AuthKey_<KEYID>.p8`; the workflow writes it to disk |
| `TAURI_SIGNING_PRIVATE_KEY` | The updater private key (file contents) |
| `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` | Its password |

The API key needs the Developer role to notarize.

### Updater key

Generate the minisign key pair once and keep the private key and password in a
password manager:

```sh
pnpm --dir desktop tauri signer generate -w ~/.tauri/zephium-updater.key
```

The public key (the `.pub` file contents) is embedded in
`desktop/tauri.conf.json` at `plugins.updater.pubkey`. Installed copies trust
only that key: losing the private key or changing the public key strands every
existing install on its current version.

### Repository

- The repository must be public: build provenance attestations and the
  `releases/latest/download/…` links depend on it.
- Protect `v*` tags with a ruleset so only maintainers can create them.

## Cutting a release

1. **Refresh the blocker seed.** EasyList asks to be refreshed every four days,
   and the release gate rejects a seed past that point, so do this right
   before tagging:

   ```sh
   curl -fsSL -o /tmp/easylist.txt https://easylist.to/easylist/easylist.txt
   curl -fsSL -o /tmp/easyprivacy.txt https://easylist.to/easylist/easyprivacy.txt
   cargo xtask update-blocker-seed --easylist /tmp/easylist.txt \
     --easyprivacy /tmp/easyprivacy.txt \
     --license assets/blocker-seed/v1/LICENSE-CC-BY-SA-3.0.txt
   ```

   Then copy the new WebKit digest into the native seed probe and its policy
   test, which pin it (`scripts/ci/probe_macos_blocker_seed.swift` and
   `scripts/ci/test_macos_blocker_seed_probe.sh`):

   ```sh
   jq -r '.compilers[] | select(.target == "webkit") | .native_artifact_sha256' \
     assets/blocker-seed/v1/compile-report.json
   ```

2. **Bump the version** in `desktop/Cargo.toml` (`[package] version`, e.g.
   `1.0.0-beta.1`). It is the only version source: `tauri.conf.json` has none.
   Run `cargo check -p zephium-desktop` so `Cargo.lock` follows.
3. **Run the release gate locally.** It is the same check the workflow runs
   first: strict engine-floor and advisory reviews, seed freshness, and
   outstanding vendor fixes.

   ```sh
   cargo xtask check-release-engine-security
   ```

4. Merge to `main` with CI green.
5. **Tag and push** the merged commit:

   ```sh
   git tag -a v1.0.0-beta.1 -m "Zephium 1.0.0-beta.1"
   git push origin v1.0.0-beta.1
   ```

6. **Review the draft** once the workflow finishes. For a stable version,
   complete the exact-artifact qualification below and use **Publish qualified
   stable release**. For a prerelease, install the DMG and Windows installer and
   review the notes before publication. Keep "Set as the
   latest release" checked and leave "Set as a pre-release" unchecked, even for
   betas: `releases/latest` skips pre-releases, and both the website and the
   updater resolve through it.

To rebuild a tag (for example after a flaky runner), run **Actions → Release →
Run workflow** with the tag, or `gh workflow run release.yml -f tag=v1.0.0-beta.1`.
An existing draft for that tag is replaced; a published release is never
touched.

## Stable qualification and publication

Draft creation requires every WebKit component shard as well as main CI, both
build/sign jobs and the release security gate. Components run without retries.
A green hosted build proves source/API coverage; it does not supply device
qualification. Drafts are candidates, not proof that native release gates passed.

For a stable `vMAJOR.MINOR.PATCH` candidate, download the draft's final assets and
retain device logs for **both** `darwin-aarch64` and `windows-x86_64`. Each platform
must pass native behavior, hostile pages, teardown, profile erasure, endurance,
platform signing, updater signing and provenance against these exact bytes.
Record the OS/engine versions, named device and reviewer. A source change,
rebuild, signature change or asset replacement invalidates that evidence.

Upload `qualification.json` and the retained `qualification-*.log` files to the
existing draft (`gh release upload <tag> <files>`). The manifest schema is:

- `schema_version`: `1`; `commit`: the candidate's full lowercase Git SHA;
  `tag`: its stable annotated tag; `qualified_at`: an RFC 3339 UTC timestamp.
- `artifacts`: an object mapping **every** published filename listed below,
  including `.sig`, `latest.json` and `SHA256SUMS`, to its lowercase SHA-256.
- `platforms`: exactly `darwin-aarch64` and `windows-x86_64`. Each has nonempty
  `os`, `engine`, `device`, `reviewer` strings and a `checks` object.
- Every `checks` object has exactly `native`, `hostile_pages`, `teardown`,
  `profile_erasure`, `endurance`, `platform_signature`, `updater_signature`,
  `provenance`. Each value has `status: "passed"`, `file` naming a retained
  `qualification-<name>.log`, and that file's `sha256`. Do not label pending
  device work as passed or substitute a hosted unit test for a native check.

Run the validator locally against the downloaded assets and evidence:

```sh
python3 scripts/release/validate_qualification.py <download-directory> \
  --commit <candidate-sha> --tag <stable-tag>
```

The owner must create GitHub environment **`stable-release`** with required
maintainer reviewers, prevent self-review, disallow administrator bypass where
available, and restrict deployments to protected `main`/release tags. Protect
`v*` tags against unauthorized creation, updates and deletion. Then dispatch
**Publish qualified stable release** with the stable tag. It requires successful
main CI and the complete release workflow for the same commit, verifies each
artifact/evidence digest, refuses evidence older than seven days or future-dated,
and verifies GitHub provenance before publishing the existing draft. The workflow
never rebuilds or replaces the qualified assets.

The manifest binds reviewed evidence to bytes; it cannot determine whether a
human's device result is truthful. Environment approval is the accountable review
of those retained results. Repository administrators can still publish through
GitHub's UI/API or change protection settings; this workflow does not remove that
administrative authority. The release policy requires stable publication through
this gate. Environment/ruleset setup and actual native evidence remain owner work.

## Published assets

The website links `releases/latest/download/<name>`, so these names are a
contract:

| Asset | Purpose |
| --- | --- |
| `Zephium-macOS-arm64.dmg` | macOS download |
| `Zephium-macOS-arm64.app.tar.gz` + `.sig` | macOS updater payload |
| `Zephium-Windows-x64-setup.exe` + `.sig` | Windows download and updater payload |
| `latest.json` | Updater manifest (`darwin-aarch64[-app]`, `windows-x86_64[-nsis]`) |
| `SHA256SUMS` | Digests of every other asset |

Renaming does not invalidate an updater signature: minisign signs the bytes,
and the build-time file name in its trusted comment is not checked by the
updater.

## What the workflow verifies

- The tag is `v` + the `zephium-desktop` version, valid semver, and
  `tauri.conf.json` carries no competing version.
- `cargo xtask check-release-engine-security` passes.
- macOS: `codesign --verify --deep --strict`, the signing team is
  `APPLE_TEAM_ID`, Gatekeeper (`spctl`) accepts the app, the app and the DMG
  are notarized and stapled, the main executable's entitlements are exactly
  camera and microphone, and no other Mach-O carries any.
- Both updater signatures verify against the public key in
  `desktop/tauri.conf.json`, and the asset set is exactly the one above.
- Build provenance is attested for the DMG, the updater archive and the
  installer (`gh attestation verify <file> --repo zephium-browser/Zephium`).

The macOS dSYM and Windows PDB are kept as workflow artifacts for 90 days.
Download them for any release you need to symbolicate later.

## Windows signing

SignPath integration is **inactive** until the accepted project's certificate is
issued and the owner completes the setup below. No signing request is sent while
all three configuration values are absent. Partial configuration fails the release;
drafts remain explicitly labelled unsigned
while setup is pending. No secret belongs in an untrusted PR job.

The owner creates these exact SignPath resources:

- Project slug **`zephium`**, linked to the public
  `zephium-browser/Zephium` repository and GitHub.com Trusted Build System.
- Signing policy **`release-signing`**, using the issued production certificate,
  approved release submitters and human approval, restricted to this repository's
  `.github/workflows/release.yml`, protected `v*` tags and GitHub-hosted runners.
- Artifact configuration **`windows-nsis`**: a ZIP root (the upload-artifact
  envelope) containing exactly one PE `Zephium_*_x64-setup.exe`, with
  Authenticode signing and timestamping. NSIS is treated as a PE file; this signs
  the downloaded setup, and does not claim signatures on its embedded payload.
- Install the SignPath GitHub App and grant this repository access as required
  by SignPath's origin verification policy.

Then add repository Actions secrets **`SIGNPATH_API_TOKEN`** (a submitter token
restricted to the project/policy) and **`SIGNPATH_ORGANIZATION_ID`** (the UUID
from the dashboard), plus Actions variable **`SIGNPATH_SIGNER_SUBJECT`** with
the issued certificate's complete, exact X.500 Subject. Do not guess the subject
from the product name or activate using a test certificate. The existing updater
key secrets are still required independently.

The Windows job uploads `signpath-unsigned-windows-x64`, waits for approval,
verifies `Get-AuthenticodeSignature` is `Valid`, checks the exact subject and a
timestamp, then replaces the setup. Only afterwards does
`cargo run --locked -p xtask -- sign-windows-updater <setup> <version>` regenerate
and verify the updater signature over the final bytes. Signing failures never
fall back to unsigned assets. The action is pinned to verified v3.0 commit
`f6d04783b4569d051e0c80105fe66e82819d0092`.

Before the first signed public release, qualify the exact downloaded setup on
a clean Windows device: expected publisher, trust chain, timestamp, final hash,
installation, updater signature and provenance. The accepted project and pending
certificate alone do not establish those results. Follow the
[SignPath GitHub integration](https://docs.signpath.io/trusted-build-systems/github)
and [artifact reference](https://docs.signpath.io/artifact-configuration/reference).

Until then, SmartScreen judges each installer by its own download reputation.
After publishing, submit `Zephium-Windows-x64-setup.exe` at
<https://www.microsoft.com/wdsi/filesubmission> as a software developer
("Incorrectly detected as malware/malicious" when it is flagged). Keep the
asset name and download URL unchanged between releases, and keep the bundle's
`publisher` at `Zephium`: Windows keys the per-user install by it.

## Recovery

- **Before publishing**, anything can be redone: delete the draft, fix the
  cause, and rerun. If the tagged source was wrong, delete and recreate the
  tag, or simply bump the version.
- **After publishing**, never replace assets, edit binaries, or delete the
  release or tag. Users and the updater may already hold those bytes. Fix
  forward with a higher version (`1.0.0-beta.2`).
- If the updater private key leaks, ship a release whose embedded key is new,
  signed with the old key, and treat it as a security incident.
