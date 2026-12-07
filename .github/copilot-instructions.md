# Copilot Instructions

This repo is a collection of **agent skills** (prompt files), not an application. There is no build, test, or lint tooling, no package manifest, and it is not a git repository. "Changing the code" means editing Markdown/YAML prompts, so the work is wording and cross-references between skills.

## Layout of a skill

Each top-level directory is one skill:

- `SKILL.md` — required. YAML frontmatter (`name`, `description`, optionally `disable-model-invocation: true`) followed by the prompt body. `name` matches the directory name.
- Supporting `*.md` files (e.g. `tdd/tests.md`, `grill-with-docs/ADR-FORMAT.md`) — linked from `SKILL.md` with relative links and loaded on demand.
- `agents/openai.yaml` (optional) — OpenAI/Codex UI metadata: `interface.display_name`, `interface.short_description`, and `policy.allow_implicit_invocation`. Keep it in sync with the skill's `SKILL.md` when the skill's purpose or invocation policy changes. Skills with `disable-model-invocation: true` in `SKILL.md` (`setup-repo`, `implement`) should have `allow_implicit_invocation: false`.

## How the skills fit together

The skills form a pipeline, and they assume each other's conventions:

1. `/setup-repo` — run once per target repo. Records the issue tracker choice (GitHub via `gh`, GitLab via `glab`, local markdown under `.scratch/<feature>/`, or other) in `issue-tracker.md`, plus the triage label vocabulary. Other skills say "the issue tracker should have been provided to you — run `/setup-repo` if not."
2. `/grill-with-docs` — interview the user about a plan in rounds (design-tree "frontier" questions, each with a recommended answer). Maintains `CONTEXT.md` (glossary only, no implementation detail; `CONTEXT-MAP.md` for multi-context repos) and `docs/adr/NNNN-slug.md` ADRs, both created lazily.
3. `/to-prd` — synthesizes conversation into a PRD and publishes it with the `ready-for-agent` label. Does not interview.
4. `/to-issues` — splits a plan/PRD into tracer-bullet vertical slices (HITL vs AFK), confirms the breakdown with the user, then publishes issues in dependency order.
5. `/implement` — builds from a spec/tickets using `/tdd`, then runs `/code-review`, then commits to the current branch.
6. `/tdd` — red→green loop; tests only at seams the user has pre-agreed. Reference docs: `tests.md`, `mocking.md`.
7. `/code-review` — two-axis review (Standards and Spec) run as parallel sub-agents, reported separately and never merged or reranked. Includes a fixed Fowler smell baseline that repo-documented standards override.

Downstream skills read `CONTEXT.md` and ADRs so that issue titles, test names, and PRDs use the project's domain vocabulary.

## Conventions

- Skills refer to each other by slash command (`/tdd`, `/code-review`, `/setup-repo`). When renaming a skill, grep for all references, including the `description` fields and the `agents/openai.yaml` files.
- Skill `description` frontmatter is the trigger text for model invocation. Say what the skill does and "Use when…", and keep it specific.
- Prompts are written as direct instructions to the agent. Avoid hard-coded file paths and code snippets in generated artifacts (PRDs, issues). The skills explicitly say they go stale.
- Skills that need facts from the environment tell the agent to look them up (or dispatch a sub-agent), not ask the user. Decisions go to the user.
- Skills that spawn sub-agents specify that each starts with a fresh context and that the parent pastes in everything the sub-agent needs.
- Generated docs are created lazily, only when there is something to write.
- Some skills reference names that aren't in this repo (`to-tickets`, `triage`, `to-spec` in `setup-repo`; a `codebase-design` skill in `tdd`). Don't assume they exist. Verify before adding more references to them.
