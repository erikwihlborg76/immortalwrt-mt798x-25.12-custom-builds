# Tasks

[Documentation index](../../README.md#documentation)

These specifications describe scoped assignments. They are separate from the permanent guidance in [AGENTS.md](../../AGENTS.md); their presence does not authorize execution.

## Current specifications

| Specification | Scope |
| --- | --- |
| [Prepare upstream development environment](completed/prepare-upstream-development-environment.md) | Completed source preparation, revision pinning and effective-tree tooling |
| [Investigate Wi-Fi low latency](investigate-wifi-low-latency.md) | Driver latency and queue investigation; observe the specification's hypothesis and implementation limits |
| [Review agent instructions](maintenance/review-agent-instructions.md) | Repeatable maintenance, executed on demand |

Read each specification's frontmatter and acceptance criteria for its current status and boundaries. User instructions for the assigned work take precedence. Do not execute another pending task or create its deliverables merely because a specification mentions it as background or desired tooling.

## Lifecycle and evidence

- Keep active one-time tasks under `docs/tasks/`. Update status and acceptance criteria to reflect completed work and unresolved limitations; an investigation with unperformed measurements must say so.
- After a one-time task's agreed deliverables are complete, mark it complete and move it to `docs/tasks/completed/`, creating that directory when needed. Update references and retain the scope and completion record.
- Keep repeatable maintenance specifications under `docs/tasks/maintenance/` after execution. Record each execution's outcome and validation separately rather than marking the reusable specification complete or moving it.
- Store raw investigation notes, temporary plans, execution reports, benchmark results, logs and generated findings under ignored `logs/`, such as `logs/research/<date>-<topic>/`. Keep external checkouts under ignored `upstream/` or reuse existing ignored source caches.
- Update the relevant existing guide for necessary sanitized implementation decisions and reproducible procedures. Do not create tracked `docs/research/` or `docs/plans/` directories as a default destination for findings.

Report which acceptance criteria were met, tests actually run and any remaining source, build, hardware or benchmark limitations. Do not convert an unverified hypothesis into an implemented default or a measured performance claim.
