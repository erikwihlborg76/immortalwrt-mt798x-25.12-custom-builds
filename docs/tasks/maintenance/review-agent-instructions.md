---
title: Review and Improve Repository Agent Instructions
type: maintenance
execution: on-demand
repeatable: true
scope: repository
---

# Review and Improve Repository Agent Instructions

Review and improve the current `AGENTS.md` and any other existing agent instructions in this repository.

## Objective

Ensure that the agent instructions provide a clear, accurate, efficient and maintainable foundation for AI-assisted development, source code investigation, firmware customisation, testing and documentation.

The instructions should enable agents to work efficiently and independently while maintaining firmware stability, reproducibility and compatibility with the primary upstream repository.

## Review the repository

Before modifying the instructions, inspect:

- Repository structure.
- Existing `AGENTS.md` files.
- README and project documentation.
- GitHub Actions workflows.
- Build configurations and device profiles.
- Custom patches.
- UCI defaults.
- Development and validation tools.
- Existing tests.
- Source-locking and patch application mechanisms.
- Upstream source preparation mechanisms.
- `.gitignore`.
- Pending and completed task specifications.

Validate all existing instructions against the actual repository implementation. Identify instructions that are outdated, inaccurate, redundant, ambiguous or unnecessarily restrictive.

## Areas to improve

### Project context

Ensure the instructions accurately describe:

- The purpose and scope of this repository.
- Supported devices and hardware platforms.
- ImmortalWrt 25.12 as the target platform.
- Use of the proprietary MediaTek Wi-Fi driver.
- Supported router and access point variants.
- The relationship between upstream source code and project-specific customisations.

### Upstream source management

Clearly establish the hierarchy of upstream repositories:

- Chasey-dev: authoritative upstream source.
- SuperKali: secondary comparative reference.
- Padavanonly: historical OpenWrt 24.10 reference.
- MediaTek: vendor implementation and SDK reference.

Ensure agents understand how to:

- Prepare and reuse local upstream source repositories.
- Identify the relevant upstream commit.
- Reproduce the source tree used by a particular firmware release.
- Investigate unmodified and patched source trees.
- Locate driver source code distributed through external archives or feeds.
- Avoid unnecessary downloads and repeated source preparation.
- Protect existing local changes.
- Avoid committing external source code.

Validate instructions against the existing source-locking and upstream preparation tooling.

### Development principles

Establish clear guidelines for:

- Reusing existing tools and functionality.
- Avoiding unnecessary duplication.
- Maintaining compatibility with the primary upstream.
- Minimising the long-term maintenance burden of custom patches.
- Separating upstream functionality from project-specific changes.
- Preserving existing functionality unless changes are intentional.
- Preferring maintainable solutions over temporary workarounds.
- Keeping changes narrowly scoped to the task.
- Avoiding speculative configuration changes.
- Considering differences between MT7981 and MT7986.
- Considering differences between router and access point deployments.

### Technical investigation

Ensure agents are instructed to:

- Prefer local source code analysis when source trees are available.
- Verify functionality against the actual target implementation.
- Trace configuration parameters through the complete implementation chain.
- Investigate build-time and runtime dependencies.
- Distinguish configuration declarations from implemented functionality.
- Verify assumptions about proprietary driver behaviour.
- Record relevant source revisions and source code references.
- Distinguish verified findings, inferred behaviour and unverified assumptions.
- Avoid treating older driver implementations as authoritative for the current platform.

### Testing and validation

Review and improve instructions covering:

- Existing automated tests.
- Regression testing.
- Build validation.
- Patch compatibility.
- UCI configuration validation.
- Device-specific behaviour.
- Router and access point variants.
- Firmware upgrade behaviour.
- Runtime verification.
- Performance benchmarking.

Require agents to run relevant tests before considering implementation tasks complete.

Agents must clearly report tests that could not be performed and explain any remaining limitations.

Do not require full firmware builds for changes that can be adequately validated through narrower tests.

### Task management

Ensure a consistent approach to:

- Pending task specifications.
- Completed tasks.
- Technical investigations.
- Research findings.
- Implementation plans.
- Acceptance criteria.
- Recording unresolved questions.
- Documenting completed work.

Review whether the existing directory structure and naming conventions are appropriate.

Task specifications should remain separate from permanent agent instructions.

Do not automatically execute unrelated pending tasks simply because they exist in the repository.

### Documentation

Establish clear expectations for:

- Keeping documentation synchronised with implementation changes.
- Updating existing documentation instead of unnecessarily creating new files.
- Avoiding duplicated information.
- Recording significant architectural and technical decisions.
- Providing reproducible instructions.
- Documenting limitations and known issues.

Prefer concise, structured and technically accurate documentation.

### Git and repository hygiene

Ensure instructions cover:

- Git-ignored upstream source repositories.
- Generated files and temporary build artifacts.
- Protection of credentials and sensitive information.
- Preservation of unrelated local changes.
- Avoidance of destructive Git operations.
- Review of changes before committing.
- Keeping commits focused on the assigned task.

## Agent instruction design principles

Apply the following principles when improving the instructions:

- Keep the root `AGENTS.md` concise and focused on permanent, repository-wide guidance.
- Avoid unnecessarily increasing the context consumed during every agent session.
- Use references to existing documentation for detailed procedures.
- Avoid duplicating information already maintained elsewhere.
- Avoid embedding large task specifications in `AGENTS.md`.
- Use directory-specific `AGENTS.md` files only where genuinely useful.
- Avoid conflicting or overlapping instructions.
- Use explicit, actionable language.
- Clearly distinguish mandatory requirements from recommendations.
- Avoid hardcoding information that can be reliably obtained from existing configuration files or tooling.
- Prefer a single authoritative source for information that changes over time.
- Make instructions sufficiently flexible to support future development tasks without requiring frequent modifications.

## Execution

1. Inspect and understand the existing repository and agent instructions.
2. Identify deficiencies, inconsistencies and opportunities for improvement.
3. Determine whether instructions should be removed, consolidated, relocated or added.
4. Update `AGENTS.md` and other relevant agent instruction files.
5. Update supporting documentation where necessary.
6. Verify all file references, commands and technical statements against the repository.
7. Review the resulting changes for clarity, consistency and unnecessary complexity.

Implement the improvements directly rather than only providing recommendations.

Do not modify firmware functionality, build configurations, driver patches or CI behaviour as part of this task.

Do not implement unrelated pending development tasks.

## Expected outcome

The resulting agent instructions should make future Codex sessions:

- More efficient.
- More autonomous.
- More technically accurate.
- More consistent.
- Less dependent on repeated user instructions.
- Less likely to introduce regressions.
- Less likely to make unsupported assumptions.
- Better aligned with the repository's existing architecture and development practices.

## Final report

Provide a concise summary containing:

- Identified deficiencies in the original instructions.
- Improvements implemented.
- Files created, modified or removed.
- Important decisions and their rationale.
- Validation performed.
- Remaining limitations or unresolved questions.

Prioritise practical improvements over documentation volume. The objective is better agent behaviour, not a larger `AGENTS.md`.
