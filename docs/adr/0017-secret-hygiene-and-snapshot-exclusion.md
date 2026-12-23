# ADR 0017: Secret hygiene and snapshot exclusion boundary

Status: Accepted, retrospective, inferred 2026-12-23
Date: 2026-12-23
Owners: Nicolas Cravino / sw30labs

## Context

Nightshift reads repository files into local LLM prompts (critic freeze and writer turns), applies model-generated file edits, and commits or reverts paths in operator clones under `~/REPOS`. Real developer clones routinely contain `.env` files, private keys (`id_rsa`, `id_ed25519`, `*.pem`, `*.p12`, `*.key`), and credential JSON files (`credentials.json`, `secrets.json`), as well as symlinks that could point outside the clone or at blocked files. Without a deterministic exclusion boundary enforced across snapshots, writes, commits, and reverts, secrets could leak into model context or be mutated and committed, or a single bad model proposal could abort an otherwise healthy overnight run.

## Decision

Enforce a deterministic secret and boundary filter across every filesystem touchpoint:

- **Blocked names and suffixes**: `src/nightshift/safety.py` blocks `.env*` (except the template allowlist `.env.example`, `.env.sample`, `.env.template`), `credentials.json`, `secrets.json`, `id_rsa`, `id_ed25519`, any path under `.git/`, and suffixes `.pem`, `.p12`, `.key`.
- **Snapshot exclusion**: `read_snapshot` (`src/nightshift/graph.py`) lists only git-visible files (`git_visible_files`), skips gitignored and blocked paths, and validates every path with `_snapshot_path` -> `assert_inside_repo` so symlinks cannot smuggle secrets or out-of-repo files into prompts.
- **Fail-soft writer skip**: `Writer` (`src/nightshift/llm.py`) refuses and records blocked secret paths instead of aborting the entire night, and both `WRITER_SYSTEM` and `critic_brief_system` explicitly forbid proposing or executing secret rotation, reading, or commits.
- **Git containment**: `commit_paths` and `revert_paths` (`src/nightshift/gitops.py`) skip blocked paths, junk caches, absolute paths, `..` escapes, and symlinked parents resolving into blocked directories.

## Consequences

### Positive
- Secrets and gitignored local files never enter critic or writer context windows, and cannot be staged or deleted by Nightshift.
- A model hallucination targeting `.env` or a key file degrades to a recorded refusal instead of crashing the overnight loop.
- Safe example templates (`.env.example`, `.env.sample`, `.env.template`) remain visible for documentation and onboarding checks.

### Negative
- Secret detection is name/suffix/gitignore-based rather than content-scanning; a secret stored in an unignored, arbitrarily named source file is not automatically detected.
- Symlinked project files are rejected by `assert_inside_repo`, which prevents Nightshift from editing legitimate symlinked paths.

## Alternatives considered

- **Abort the night on any blocked write**: Rejected in commit `90bb39c6` because a single misdirected model path should not kill the remaining valid jobs in the frozen brief.
- **Prompt-only secret rules without host enforcement**: Rejected because local models cannot be trusted as the sole security boundary.
- **Content-based secret scanning (regex/entropy)**: Not implemented; deterministic path/gitignore filtering avoids false positives on test fixtures and keeps snapshot construction fast (inferred).

## Evidence

- `src/nightshift/safety.py` — `BLOCKED_WRITE_NAMES`, `BLOCKED_WRITE_SUFFIXES`, `SNAPSHOT_OK_ENV_NAMES`, `is_blocked_name`, `is_blocked_rel`, `assert_inside_repo` (lexical symlink check), `git_visible_files`.
- `src/nightshift/graph.py` — `_list_tree`, `_snapshot_path`, `SKIP_SNAPSHOT_DIRS`, `SKIP_BODY_NAMES`, `SKIP_BODY_SUFFIXES`.
- `src/nightshift/llm.py` — `WRITER_SYSTEM`, `critic_brief_system`, fail-soft blocked-path handling in `Writer`.
- `src/nightshift/gitops.py` — `commit_paths` and `revert_paths` blocked-path, escape, and symlink-parent guards.
- `tests/test_secret_hygiene.py`, `tests/test_revert.py`, `tests/test_git_safety_regressions.py`.
- Commit `90bb39c6` ("Skip secrets in snapshots and keep the night alive"), commit `76b2c291` ("Keep revert containment and next_halt pins"), commit `ab384248` ("fix: preserve staged work and enforce literal file boundaries").

## Rationale

- Stated: `.env` and gitignored files must never enter critic or writer context; blocked secret writes are recorded and skipped instead of aborting the run; critic prompts forbid key rotation.
- (inferred) Name/suffix + gitignore filtering with lexical symlink rejection provides a zero-dependency, deterministic security boundary suited to unattended local runs.
