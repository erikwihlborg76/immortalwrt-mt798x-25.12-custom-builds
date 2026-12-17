---
title: Prepare upstream development environment
type: implementation-task
status: completed
completed: 2026-12-06
---

# Prepare upstream development environment

## Objective

Establish a reusable, reproducible local development environment for efficient agent-assisted source code investigation and firmware development. Make complete upstream source trees available locally without committing them to this repository.

This task must not change firmware functionality, existing firmware defaults or existing CI build behaviour.

## Project context

Project: https://github.com/erikwihlborg76/immortalwrt-mt798x-25.12-custom-builds

The project targets ImmortalWrt 25.12 with the proprietary MediaTek Wi-Fi driver for GL.iNet GL-MT3000 (MT7981) and Zyxel EX5601-T0 (MT7986, ubootmod).

Read the root `AGENTS.md` if present. Inspect the existing repository structure, documentation, tests and build workflow before implementing changes. Reuse existing mechanisms rather than duplicating functionality.

Relevant existing files:

- `tools/lock-build-sources.py`
- `tools/apply-build-patches.py`
- `tools/test-lock-build-sources.py`
- `.github/workflows/immortalwrt-matrix.yml`
- `README.md` (documentation index) and `docs/building.md`

## Upstream source hierarchy

1. **Primary upstream:** https://github.com/chasey-dev/immortalwrt-mt798x-rebase — branch `25.12`. This is the authoritative firmware foundation. Validate findings against the exact revision relevant to the build.
2. **Secondary reference:** https://github.com/SuperKali/immortalwrt-mt798x-rebase — closely related implementation. Prefer a verified 25.12-compatible branch for comparative analysis.
3. **Historical reference:** https://github.com/padavanonly/immortalwrt-mt798x-6.6 — targets OpenWrt 24.10. Do not assume compatibility with 25.12.
4. **Vendor reference:** https://github.com/mediatek/mtk-openwrt-feeds — MediaTek SDK and vendor patches. Verify applicable branches, versions and compatibility before drawing conclusions.

## Required directory structure

```text
upstream/                         # Entire directory ignored by Git
  chasey-dev/                     # Unmodified primary upstream
  effective-build/                # Primary upstream with project patches applied
  superkali/                      # Optional secondary reference
  padavanonly/                    # Optional historical reference
  mediatek/                       # Optional vendor reference
```

Add `/upstream/` to the root `.gitignore`, preserving existing entries. Never stage or commit downloaded repositories, external source archives, generated build trees or temporary metadata within this directory.

## Implementation requirements

### 1. Source preparation tool

Create `tools/prepare-upstream.sh` as a reusable command-line entry point. Follow existing project conventions and delegate to existing Python tooling wherever appropriate.

The tool must:

- Prepare the complete checked-out primary source tree, not a sparse subset.
- Default to the primary upstream's `25.12` branch when no explicit revision is supplied and a new checkout is needed.
- Support a specific immutable commit SHA and an existing `source-lock.json` as inputs.
- Resolve a moving branch to an immutable commit and report the resolved revision.
- Preserve the existing revision on repeated runs unless an explicit refresh or revision change is requested.
- Use shallow clones or shallow fetches by default, with an explicit way to retrieve additional history when needed.
- Clone secondary repositories only on demand; verify their available refs rather than assuming a branch name.
- Work when invoked from outside the repository root by resolving paths relative to the script or repository.
- Provide clear help, useful error messages and non-zero exit status on failure.

### 2. Source reproducibility

Reuse `tools/lock-build-sources.py` and the existing GitHub Actions source-locking approach where applicable.

- Prefer the exact upstream commit and feed revisions from a released build's `source-lock.json` when investigating that build.
- Do not silently substitute current branch HEAD for a locked revision.
- Do not silently resolve newer feed revisions when an existing lock is supplied.
- Record repository URL, requested ref, resolved commit SHA and local checkout path for each prepared tree.
- Keep generated source metadata inside the ignored directory.
- If existing tools need extension to consume a lock without re-resolving its inputs, make the smallest compatible change and add regression tests.

### 3. Effective firmware source tree

Support preparing a separate `upstream/effective-build/` checkout from the same immutable primary upstream revision.

- Reuse `tools/apply-build-patches.py` and follow the patch order and application semantics in the existing build workflow.
- Keep `upstream/chasey-dev/` unmodified as the reference baseline.
- Identify whether feeds must be prepared before applying any project patches and follow the CI sequence where relevant.
- Record the custom repository revision and patch-set identity used to prepare the effective tree.
- Clearly distinguish a patched checkout from a fully prepared build tree. Do not claim that all package or driver sources are present unless they have actually been retrieved and prepared.
- Avoid compiling firmware or downloading all build dependencies merely to inspect source code.

### 4. Idempotency and local safety

- Reuse valid existing checkouts instead of downloading them again.
- Verify the repository origin and checked-out revision before reuse.
- Detect unexpected tracked changes and untracked files before operations that could overwrite them.
- Distinguish tool-generated patches in the effective tree from unexpected user modifications.
- Never automatically discard local changes, run destructive cleanup or overwrite an unrelated directory.
- Fail safely and explain how to resolve conflicts.
- Do not require network access when existing local sources already satisfy the requested revision and operation.

### 5. Agent integration and documentation

Update or create root `AGENTS.md` as appropriate, preserving unrelated existing instructions. Document the upstream hierarchy and instruct agents to reuse local checkouts before requesting individual files from GitHub.

Document the preparation command, supported options, revision pinning, refresh behaviour, optional reference repositories and effective-tree preparation in `docs/building.md`. Update the documentation index in `README.md` if appropriate.

Explain that:

- `git -C upstream/chasey-dev grep` searches the tracked upstream source directly.
- Root-level searches may omit ignored directories; use an explicit path and `rg --no-ignore` where appropriate.
- Proprietary MediaTek driver sources may be supplied as package archives or separate build inputs rather than tracked directly in the upstream repository.
- Local ignored directories persist between local Codex sessions but may not exist in fresh cloud environments. Document how to use the preparation tool from a cloud environment setup script; do not assume agent-phase internet access is available.
- Persistent project modifications belong in the existing `patches/`, `defconfig/`, `uci-defaults/`, `tools/` and workflow mechanisms, not in external checkouts.

## Testing

Add automated tests consistent with the existing test conventions. Prefer temporary local Git repositories or fixtures for deterministic testing without requiring large network downloads.

Cover at least:

- Initial checkout and repeat invocation.
- Explicit revision selection and source-lock handling.
- Explicit refresh behaviour.
- Incorrect repository origin.
- Protection of existing local changes and unrelated directories.
- Effective-tree patch application and repeated preparation.
- Optional reference checkout selection.
- Failure handling for unavailable revisions.
- Verification that `/upstream/` is ignored by the parent repository.

Run relevant existing source-locking and patch-related tests. Perform a real upstream checkout smoke test if network access and available resources permit. Report any tests that could not be run.

## Acceptance criteria

- [x] `/upstream/` is excluded from Git tracking.
- [x] `tools/prepare-upstream.sh` exists and provides documented help and options.
- [x] The primary upstream can be prepared at branch `25.12` or a specific commit.
- [x] Existing build source locks can be reused without changing locked revisions.
- [x] A separate effective source tree can be prepared using project patches.
- [x] Secondary reference repositories are prepared only when requested.
- [x] Repeated invocations reuse suitable existing checkouts safely.
- [x] Local changes are protected against destructive operations.
- [x] Source revisions and preparation status are reported.
- [x] Agent instructions and usage documentation are updated.
- [x] Relevant tests pass, or limitations are explicitly documented.
- [x] Existing firmware functionality and CI build behaviour remain unchanged.
- [x] No external source code is staged or committed to the project repository.

## Deliverables

Implement the tooling, Git ignore rule, tests and documentation. At completion, report the files changed, example commands for normal usage and locked-revision analysis, tests executed, and any unresolved limitations.

Do not begin the Wi-Fi low-latency investigation as part of this task. That is a separate task defined in `docs/tasks/investigate-wifi-low-latency.md`.

## Completion record

Implemented the shell entry point and Python source-preparation helper, reusing the existing lock and patch tools. The helper supports immutable locks, explicit refs/refreshes, optional pinned feed checkouts, reference repositories, history fetching and safe reuse of an unmodified reference tree and a separately patched effective tree. Metadata records the upstream and patched HEAD, project revision, patch-set hash and preparation scope.

Validated with 26 preparation tests (25 passed, one POSIX-only test skipped on Windows) and all nine existing source-lock/patch tests. A real primary and effective checkout were prepared at upstream commit `573c5cd287b2a27308f187903c288f0292b81946`; both project patches applied, and a locked repeat succeeded with network Git protocols disabled. The shell entry point was also exercised from outside the repository on Windows using Git Bash. Validation details and temporary fixtures remain under ignored `logs/`.

The helper prepares source references rather than full firmware build trees: optional feeds are checked out but not installed, external package/driver archives are not prepared, and feed-targeting patches require a separate tree prepared through the CI sequence. No firmware compilation, hardware changes, CI modifications or Wi-Fi investigation were performed. The POSIX-only automated shell test is skipped on Windows; the equivalent manual Git Bash smoke test passed.
