# Repository agent instructions

## Project and scope

This repository builds ImmortalWrt 25.12 for GL.iNet GL-MT3000 (MT7981) and Zyxel EX5601-T0 ubootmod (MT7986), using the proprietary MediaTek `mt_wifi` driver. Both devices have router and access point variants.

Start with [README.md](README.md) and the documentation relevant to the assignment. The [workflow](.github/workflows/immortalwrt-matrix.yml), [defconfig](defconfig/), [patches](patches/) and [UCI defaults](uci-defaults/) define current behavior; task proposals do not change it.

## Task boundaries

- Execute the assigned task and respect its acceptance criteria and implementation limits. Use [task conventions](docs/tasks/README.md) to distinguish pending work, completed work and repeatable maintenance.
- Read other specifications only when relevant. Do not automatically execute pending tasks or implement missing tooling as an incidental prerequisite.
- Keep changes focused. Preserve existing functionality unless the assignment intentionally changes it; consider both chipsets, router/AP roles and upgrades with preserved settings.
- Inspect Git status before editing and preserve unrelated work, including untracked files. Review the diff before any commit; stage only the intended files.

## Source investigations

- Chasey-dev is authoritative. SuperKali is comparative, Padavanonly is historical OpenWrt 24.10 material, and MediaTek is a vendor/SDK reference. Repository links and source procedures are maintained in [Building and validation](docs/building.md#upstream-source).
- Reuse suitable local sources first. Put new external checkouts in ignored `upstream/`, with separate unmodified `chasey-dev/` and patched `effective-build/` trees; existing ignored source caches can also be reused.
- Verify origin, revision, tracked changes and untracked files before changing a checkout. Reproducible source material may still contain valuable local work; do not reset, clean or overwrite unexpected changes.
- For a particular firmware build, use its `source-lock.json`, pinned feeds and this repository's corresponding revision. For future builds, resolve the configured upstream ref once. Record immutable revisions and do not silently refresh them.
- Use `sh tools/prepare-upstream.sh` to prepare or reuse local sources; see [preparation commands](docs/building.md#preparation-commands) for locked inputs, patched trees and optional references. Check the current `--help`; a pending specification is not an implemented tool or a standing prerequisite.
- Search explicit ignored paths with `rg --no-ignore` or use `git -C upstream/chasey-dev grep PATTERN`. Fetch additional history, comparison repositories, feeds or driver archives only when needed. Record archive versions and verify package-declared checksums.
- Trace a setting through build options, package dependencies, templates, UCI/DAT conversion, driver parsing, chipset/feature guards and runtime use. Distinguish units, scope and defaults. A profile entry or successful command alone does not establish that a feature works.
- Label source-confirmed behavior, runtime observations, measurements, inferences and unresolved assumptions separately, with commit/file/function references. Verify historical and `mt76` examples against the target vendor implementation.

## Implementation and validation

- Reuse existing tools and configuration paths. Keep persistent changes in this repository's patches, configurations, defaults, tools or workflows; changes made only in an ignored checkout are not an implementation.
- Minimize custom patch maintenance and validate compatibility with the primary upstream. Use [the patch helper and CI sequence](docs/building.md#local-source-investigations); account for its index changes and partially applied patches after failure.
- Prioritize everyday stability. Do not present speculative Wi-Fi, timing, acceleration or queue settings as safe improvements. Performance claims require repeatable measurements on the applicable device and role.
- Run the [relevant existing checks](docs/building.md#local-checks) before considering implementation complete. Add regression coverage when behavior or failure handling changes. Documentation-only work needs reference/factual checks, not a full firmware build.
- For defaults changes, cover both devices, both roles, role transitions, preserved configuration and failures. For package/config changes, inspect the expanded `make defconfig` output and existing profile/package guards.
- Report validation actually performed and any unavailable build, native integration, hardware, upgrade or benchmark checks. Static checks do not prove runtime reliability or acceleration.
- Update existing documentation alongside behavior changes. Keep README concise, put details in the existing guides, and write each prose paragraph on one source line without manual wrapping.

## Data and repository hygiene

- Keep downloaded logs, generated findings, benchmark results, raw research notes, temporary plans and test artifacts under ignored `logs/`. Keep external checkouts and source archives ignored; never force-add them.
- Logs can contain credentials even when collection does not explicitly query secrets. Follow [diagnostic privacy guidance](docs/diagnostics.md#saved-data-and-privacy); do not copy private captures, identifiers or secret values into committed files or reports intended for sharing.
- Commit only project changes and necessary sanitized documentation. Use existing documentation for durable implementation decisions; do not create tracked research/plan directories merely to store an investigation's output.
