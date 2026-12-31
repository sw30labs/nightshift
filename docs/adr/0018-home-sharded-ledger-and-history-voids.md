# ADR 0018: Home-sharded ledger persistence and history-void memory

Status: Accepted, retrospective, inferred 2026-12-23
Date: 2026-12-23
Owners: Nicolas Cravino / sw30labs

## Context

Nightshift writes per-night outcomes to `.nightshift/ledger.json` on the `night/*` branch. If the operator deletes or does not merge a failed or unwanted `night/*` branch in the morning, the clone's default branch no longer contains that night's ledger entries, causing subsequent nights to re-propose and re-fail the exact same upgrades indefinitely. At the same time, mixing portfolio-wide data into the per-repo void prior would break single-clone history-void semantics (ADR 0004).

## Decision

Maintain a dual-write per-repository ledger combining the clone's `.nightshift/ledger.json` with an out-of-tree home shard at `~/.nightshift/ledger/<sha12>.json` (keyed by `repo_id = sha1(resolved_path)[:12]`):

- **Merged read, dual write**: `load_ledger(repo, home=)` (`src/nightshift/ledger.py`) merges clone and home entries by `(check_hash, frozenset(paths))` so memory survives deleted or unmerged `night/*` branches; `save_ledger` writes both locations.
- **Attempted-only voiding**: `history_void_reason` voids a newly frozen upgrade as `duplicate_of_history` (if previously `done`) or `failed_before:<night>` (if previously `attempted` and not done). Upgrades from a prior night that never reached `host_check` (`attempted=False`) remain eligible for retry.
- **Optional near-duplicate matching**: When `NIGHTSHIFT_NEAR_DUP` is enabled, `history_match` also matches entries with identical source paths and title Jaccard similarity >= 0.5.
- **Bounded prompt injection**: `ledger_snapshot_block` caps the prior-night ledger summary injected into snapshots at 8 KB (`LEDGER_SNAPSHOT_MAX`) and is passed to both freeze and writer snapshots via `home=`.

## Consequences

### Positive
- Dropping a bad `night/*` branch with `git branch -D` does not erase Nightshift's memory of what already failed on that repo.
- Unattempted upgrades (for example, skipped due to clock halt) are not permanently poisoned.
- Freeze-time `oe` vs `de` lens detection (`freeze_lens_hint`) reflects true operational history even before branches are merged.

### Negative
- Moving or renaming a local clone changes its resolved path and therefore its `sha12` home shard key, orphaning prior home-shard memory.
- `load_ledger` keeps one latest entry per `(check_hash, paths)` key, so intermediate historical runs for the same key are overwritten rather than retained as a full time series.

## Alternatives considered

- **Clone-only `.nightshift/ledger.json`**: Rejected because unmerged or deleted `night/*` branches lost all failure memory (fixed in commit `f50ce9a4`).
- **Voiding directly from the estate `forum.json`**: Rejected in v0 (ADR 0004) to keep per-clone void semantics isolated from cross-repo forum rows.

## Evidence

- `src/nightshift/ledger.py` — `home_ledger_path`, `repo_id`, `load_ledger`, `save_ledger`, `history_match`, `is_history_duplicate`, `history_void_reason`, `merge_night_into_ledger`, `ledger_snapshot_block`, `_near_dup_enabled`.
- `src/nightshift/runner.py` — `freeze_lens_hint`, `freeze_brief` history voiding, `_commit_ledger`.
- `src/nightshift/graph.py` — `read_snapshot(..., home=)`.
- `tests/test_ledger_home.py`, `tests/test_ledger_void.py`, `tests/test_snapshot_focus.py`.
- Commit `5ddd1411` ("ledger: persist nights and void duplicate_of_history"), commit `f50ce9a4` ("Ledger memory survives unmerged nights"), commit `8ffdb6dc`.

## Rationale

- Stated: ledger memory must survive unmerged or deleted nights, and last night's attempted checks are voided rather than retried.
- (inferred) Keying home shards by `sha1(resolved_path)[:12]` avoids repo-name collisions across multiple roots without requiring a central registry or database.
