# Building and validation

[Documentation index](../README.md#documentation)

## Upstream source

The authoritative repository and ref are configured by `REPO_URL` and `BRANCH` in the [workflow](../.github/workflows/immortalwrt-matrix.yml). The current platform is ImmortalWrt 25.12 with the proprietary MediaTek `mt_wifi` driver and `mtwifi-cfg-ucode` configuration conversion.

| Source | Role |
| --- | --- |
| [Chasey-dev](https://github.com/chasey-dev/immortalwrt-mt798x-rebase) | Authoritative firmware foundation; validate changes against the relevant immutable revision |
| [SuperKali](https://github.com/SuperKali/immortalwrt-mt798x-rebase) | Comparative implementation; verify the selected ref and compatibility before adopting changes |
| [Padavanonly](https://github.com/padavanonly/immortalwrt-mt798x-6.6) | Historical OpenWrt 24.10 reference; kernel, driver and configuration compatibility must be established |
| [MediaTek](https://github.com/mediatek/mtk-openwrt-feeds) | Vendor SDK, implementation and patch reference; verify the applicable platform and version |

Each workflow run resolves the current branch once and locks the upstream commit and all Git feed commits before starting the firmware matrix. All 12 builds check out those same inputs, and CI verifies their revisions before applying local patches. Each release records the resolved upstream SHA; `source-lock.json`, `feeds.conf.lock`, `feeds.buildinfo`, and `version.buildinfo` retain source provenance. Following newer branch commits still happens at the start of the next run. These locks preserve source inputs; they do not promise identical binaries across different host environments.

## Local source investigations

Use the ignored `upstream/` directory for new external checkouts: `chasey-dev/` for an unmodified reference and `effective-build/` for project patch validation. Prepare `superkali/`, `padavanonly/` or `mediatek/` only when needed. Existing sources cached under ignored `logs/` can also be reused. Verify origin, HEAD and tracked/untracked changes before checkout, fetch or patch operations; preserve existing local work. Start with shallow checkouts and fetch more history only for an investigation that requires it.

### Preparation commands

Use [`tools/prepare-upstream.sh`](../tools/prepare-upstream.sh), backed by Python 3.9+ and Git. It resolves paths relative to this repository and works when called from another directory. On Windows, run it from Git Bash/WSL, or invoke `py -B tools/prepare-upstream.py` directly. `PYTHON` can select the shell wrapper's Python executable.

```sh
# Complete tracked upstream checkout; default source/ref come from the workflow.
sh tools/prepare-upstream.sh

# Separate checkout with this project's patches applied and committed locally.
sh tools/prepare-upstream.sh --effective

# Reproduce a build's immutable upstream and feed inputs in a separate workspace.
sh tools/prepare-upstream.sh --root upstream/release-review --lock /path/to/source-lock.json --effective --feeds

# Explicitly update moving upstream/feed refs and rebuild the effective tree.
sh tools/prepare-upstream.sh --refresh --effective

# Optional comparative source; discover and verify its remote default branch.
sh tools/prepare-upstream.sh --reference superkali

# Retrieve more history only when needed.
sh tools/prepare-upstream.sh --deepen 100
sh tools/prepare-upstream.sh --full-history
```

Use `--ref` for an explicit branch, tag or full commit SHA. A SHA pins upstream only; use `--lock` when exact feed revisions matter. `--lock` and `--refresh` cannot be combined. Optional references are `superkali`, `padavanonly` and `mediatek`; `--reference-ref NAME=REF` selects a verified ref instead of the remote default. Repository overrides are available for forks and offline fixtures; the tool never silently changes an existing checkout's origin.

A fresh checkout resolves upstream and feed refs and records them under `upstream/.prepare-upstream/`, including `source-lock.json` and `state.json`. Subsequent runs reuse the recorded revision without network access when the requested inputs are already present, even if remote branches advance. A suitable existing checkout can also be adopted offline without a lock; output explicitly identifies unresolved feed provenance until `--lock`, `--feeds` or `--refresh` supplies it. `--refresh` explicitly refreshes moving inputs; a different `--ref` or `--lock` explicitly selects other inputs. Tracked edits, untracked files, unexpected HEAD/origin changes and incomplete patch applications cause a safe failure. Inspect them or use a fresh ignored `--root`; the tool does not reset or clean checkouts. It recognizes its generated patch commits and can rebuild a clean effective tree after base or patch-set changes.

`--feeds` checks out the pinned Git feeds and writes their pinned `feeds.conf` before applying the project patches. It does not run feed installation, compile firmware or retrieve package/driver archives. The current project patches affect tracked primary-source files and do not require feeds. Feed-targeting patches are rejected by this source-only helper and require a separate tree prepared through the CI sequence. An effective checkout is therefore a patched source reference, not a fully prepared firmware build tree. Output reports upstream and patched HEAD separately, patch/source metadata records the custom repository revision and patch-set hash, and feed status identifies missing or retained older checkouts.

Local checkouts persist between local sessions but may be absent in fresh cloud environments. An environment setup script with network access can run `sh tools/prepare-upstream.sh --effective`; add `--lock /path/to/source-lock.json` for a known build and `--feeds` when feed sources are needed. During offline work, reuse those prepared inputs and report missing sources rather than substituting newer revisions. Prepare external archives separately from their package Makefiles and verify the declared hashes.

### Provenance and lower-level helpers

To reproduce the source context for a firmware build:

1. Identify both this custom repository's revision and the upstream/feed revisions in that build's `source-lock.json`. The firmware's displayed version alone is insufficient. If provenance is unavailable, state that the comparison is approximate.
2. Check out the locked upstream commit and use matching pinned feed inputs. The preparation tool's `--lock` consumes existing inputs without re-resolving them. For a full build tree, follow CI's feed update/install sequence and verify the checkouts before applying project patches. The lower-level lock helper's creation mode resolves feeds again and requires a new checkout directory; `--lock` with `--verify-checkout` verifies an existing checkout and does not restore one.
3. Use a separate effective tree at the same upstream revision and the project patches from the matching custom repository revision. Record the patch-set identity and any local changes. Apply patches using the existing helper, in the same order as CI; leave the reference tree unmodified.
4. Inspect the relevant package Makefiles for feed sources, driver archives, selected versions, checksums and package patches. Retrieve and prepare only those sources needed for the question. A patched upstream checkout does not imply that external driver sources or all build dependencies have been prepared.

When managing a full source/build tree manually, these existing commands run from this repository's root after the locked checkout and feeds are prepared, before project patches have changed HEAD:

```sh
python3 -B tools/lock-build-sources.py --verify-checkout upstream/effective-build --lock /path/to/source-lock.json
python3 -B tools/apply-build-patches.py upstream/effective-build patches
```

The patch helper discovers `.patch`/`.diff` files recursively in sorted path order, normalizes their encodings in ignored temporary files, and tries strip levels 1, 0 and 2. It applies through `git apply --index`; `--commit` additionally creates local commits, as in firmware CI. Validate locked HEAD before those commits change it. A failure can leave earlier patches applied, and a repeated application is not idempotent. Inspect the effective tree before retrying instead of resetting it or skipping a failed patch.

Record source repository/commit, file/function, configuration chain and remaining unknowns for significant conclusions. Separate source behavior from observed runtime activation and measured performance. Keep research notes, downloaded sources and reports under ignored storage; durable, sanitized implementation documentation belongs in the relevant existing guide when required by the task.

## Local features

- Corrected MediaTek country/region mappings and dedicated zero-wait DFS configuration.
- MediaTek Wi-Fi/LuCI tools and diagnostics.
- Zyxel EX5601 WAN-device validation and migration of legacy plain `eth1` references to the upstream `wan` name.
- SQM support with LuCI and CAKE.

See [`defconfig/`](../defconfig) for package, driver, and device-specific firmware selections, and [`patches/`](../patches) for local source changes.

## Build workflow

The [GitHub Actions workflow](../.github/workflows/immortalwrt-matrix.yml) runs on pushes to `main` and tags matching `v*`. Before the firmware matrix it tests source locking with local Git fixtures, runs the defaults and diagnostic suites, and builds native UCI and ucode test tools from the versions in the locked upstream tree. Integration tests exercise real UCI section/list and commit behavior and execute the patched converter across bands, domains, widths, and country transitions. The workflow then merges the shared baseline with each device config, applies local patches, installs the selected first-boot script, and compiles each role/subnet variant. It checks script syntax and rejects a generated config that drops the device or required SQM packages. Failed firmware jobs preserve `build.log`, available configuration/build metadata, and source provenance in separate diagnostic artifacts.

## Local checks

Choose checks for the affected behavior and run commands from the repository root:

| Change | Relevant validation |
| --- | --- |
| Agent instructions or documentation | Check local links, commands and factual claims against implementation; run `git diff --check` and inspect new/untracked files too |
| Source locking or patch helper | `python3 -B tools/test-lock-build-sources.py` covers local Git fixtures, locked revisions and patch encoding/failure handling |
| Upstream preparation | `python3 -B tools/test-prepare-upstream.py` covers local repositories, offline reuse, ref/lock selection, refreshes, effective patches, history and protection of local changes |
| UCI defaults | `sh -n uci-defaults/ap`, `sh -n uci-defaults/router`, `sh tools/test-uci-defaults.sh`, and the native UCI integration checks below |
| Diagnostic tooling | `pwsh -File tools/test-openwrt-diagnostics.ps1`; uses fixtures rather than a live router |
| Country/DFS converter patches | Apply patches to the relevant source revision and run the native converter checks below |
| Package/configuration or build workflow | Validate the affected devices and roles, inspect merged and expanded `make defconfig` output, and retain the existing device/SQM guards |

The preparation, source-locking and mock-defaults suites need no network access or native OpenWrt binaries. Use a POSIX shell for shell checks and PowerShell 7 for diagnostics; Windows Python invocations can use `py -B` instead of `python3 -B`.

The defaults tests cover both devices and all three release subnets, saved WAN settings, AP/router transitions, Wi-Fi inventory checks, and write/commit failures.

## Native integration checks

On Linux with native UCI and ucode tools, run:

```sh
sh tools/test-uci-integration.sh /path/to/uci
sh tools/test-mtwifi-converter.sh /path/to/patched/openwrt /path/to/ucode
```

The converter tests use the actual patched converter and schema with isolated schema-loading and DAT helper fixtures; they do not access live radios. All test fixtures remain under Git-ignored `logs/`.

CI builds the required host binaries with `tools/build-host-test-tools.py --lock ... --work-dir ... --prefix ...` using the source lock's `host_test_tools` revisions. This helper needs Git, CMake, a native compiler and the dependencies shown in the workflow; choose fresh work directories because it creates new source checkouts.

Run relevant regression checks before considering an implementation complete. A full firmware build is unnecessary for documentation-only changes. When narrower checks cannot establish package/patch compatibility, build the affected variants. Hardware, preserved-settings upgrades and performance claims need appropriate on-device validation; report what was actually tested and which checks remain unavailable.

Task status, investigation boundaries and completion conventions are described in [Tasks](tasks/README.md).
