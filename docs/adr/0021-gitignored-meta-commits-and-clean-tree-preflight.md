# ADR 0021: Gitignored .nightshift/ metadata commit separation and clean-tree preflight

Status: Accepted, retrospective, inferred 2026-12-23
Date: 2026-12-23
Owners: Nicolas Cravino / sw30labs

## Context

Target repositories (including Nightshift itself) commonly list `.nightshift/` in `.gitignore`. Nightshift still commits three metadata files on the `night/*` branch (`.nightshift/brief.json`, `.nightshift/turns.jsonl`, `.nightshift/summary.md`, and `.nightshift/ledger.json`) so morning review and merge evidence work out of the box, while keeping runtime artifacts (`.nightshift/events.jsonl`, `.nightshift/status.json`) and caches (`__pycache__`, `.pytest_cache`, etc.) out of git. In bag `b-20261024-000434`, an unscoped turn commit ran a plain `git add` on tracked `.nightshift/brief.json`, which git 2.54 refused because `.nightshift/` was gitignored, crashing the night after the job had already passed. Separately, running against a dirty, detached, or mid-rebase work tree risks mixing operator WIP into night branches.

## Decision

Separate explicit metadata commits from automatic turn commits and enforce clean-tree preflight checks:

- **Clean-tree preflight (`assert_clean_tree`)**: Refuse to start a night if the target has an in-progress git operation (`MERGE_HEAD`, `REVERT_HEAD`, `CHERRY_PICK_HEAD`, `rebase-merge`, `rebase-apply`, `BISECT_LOG`), a detached `HEAD`, or uncommitted non-meta/non-junk changes (unless `--allow-dirty` / `NIGHTSHIFT_ALLOW_DIRTY=1`). Under `--allow-dirty`, preexisting dirty paths are recorded in `ctx.preexisting`, excluded from all commits, and any frozen upgrade touching them is voided as `dirty_in_tree`.
- **Explicit vs unscoped commit rules (`commit_paths`)**:
  - Explicit metadata commits (freeze, morning summary, ledger) pass explicit `paths=[...]` and stage with `git add -f` so gitignored `.nightshift/` artifacts commit cleanly.
  - Unscoped turn commits (`paths=None`) filter out `is_meta_path(p)` and use plain `git add` (respecting `.gitignore`), so tracked files under gitignored `.nightshift/` are never swept into turn commits. Updated `brief.json` done/void flags ride the explicit forced morning summary commit instead.
- **Junk and runtime-meta exclusion**: `is_junk` (`JUNK_PARTS`, `JUNK_SUFFIXES`) and `NEVER_COMMIT_META` (`.nightshift/events.jsonl`, `.nightshift/status.json`) are always excluded from dirty detection and commits.

## Consequences

### Positive
- Self-runs and target repos that ignore `.nightshift/` no longer crash under git 2.54+ during turn commits, and nights end with a clean working tree.
- Turn commits contain only project code/test/doc changes, making `git cherry-pick` of individual keeper turns clean.
- Operator WIP and mid-rebase repositories are protected from accidental corruption.

### Negative
- During a running night, `.nightshift/brief.json` remains modified in the working tree between freeze and the morning summary commit until the explicit summary commit lands.
- `--allow-dirty` voids any upgrade overlapping preexisting dirty files, which may reduce the effective brief size on dirty repos.

## Alternatives considered

- **Force-add (`git add -f`) on every turn commit**: Rejected because unscoped force-adding would commit gitignored build artifacts, local caches, or untracked user files (commit `f4d3985e`).
- **Remove `.nightshift/` from `.gitignore`**: Rejected because Nightshift must work cleanly against any operator repo that ignores `.nightshift/`, and runtime files like `events.jsonl` should stay ignored.

## Evidence

- `src/nightshift/gitops.py` — `commit_paths` (`paths is not None` uses `-f`, `paths is None` excludes `is_meta_path(p)`).
- `src/nightshift/runner.py` — explicit `[".nightshift/brief.json", ".nightshift/turns.jsonl"]` at freeze and `[".nightshift/summary.md", ".nightshift/brief.json"]` at morning summary; `dirty_in_tree` voiding.
- `src/nightshift/safety.py` — `IN_PROGRESS_NAMES`, `JUNK_PARTS`, `JUNK_SUFFIXES`, `NEVER_COMMIT_META`, `tree_state`, `assert_clean_tree`.
- `tests/test_commit_ignored_meta.py`, `tests/test_allow_dirty.py`, `tests/test_junk_free_commits.py`, `tests/test_safety.py`.
- Commit `f4d3985e` ("freeze: force-add gitignored .nightshift meta"), commit `f50ce9a4` ("refuse dirty trees"), commit `1774ce94` ("fix(gitops): turn commits skip gitignored .nightshift/ meta; summary commit carries the brief").

## Rationale

- Stated: git 2.54 refuses plain `git add` on tracked files under an ignored directory; unscoped turn commits must honor `.gitignore`; morning summary explicitly commits `brief.json` so the night ends clean.
- (inferred) Separating turn commits from forced metadata commits also keeps per-turn commits cleanly cherry-pickable by the operator.
