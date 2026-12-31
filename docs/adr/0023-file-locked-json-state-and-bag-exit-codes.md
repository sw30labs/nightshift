# ADR 0023: File-locked atomic JSON state persistence and fail-closed bag exit codes

Status: Accepted, retrospective, inferred 2026-12-23
Date: 2026-12-23
Owners: Nicolas Cravino / sw30labs

## Context

Nightshift coordinates state across multiple concurrent actors on the same machine: a CLI or background runner thread, the local HTTP command deck polling and writing halt flags, and CLI inspection/halt commands. Unsynchronized read-modify-write on JSON files under `~/.nightshift/` allowed deck halt updates to erase runner progress or corrupt files mid-write. Separately, automated callers (such as midnight routines) rely on `nightshift bag --run` process exit codes to distinguish complete success from partial, skipped, error, or malformed-state outcomes without crashing on unexpected JSON shapes.

## Decision

Standardize all home-state persistence on advisory file locks with atomic temp-file replacement, and enforce fail-closed exit-code evaluation for bags:

- **Per-resource advisory locks + atomic replace**: `with_home_lock(home, name, fn)` (`src/nightshift/forum.py`) acquires `fcntl.LOCK_EX` on `~/.nightshift/<name>.lock` (`forum`, `bag`, `status`, `halt`, `cmm`, `priority-service`), and `atomic_write_json` / `_atomic_write_text` write to a unique temp file in the same directory before `os.replace`.
- **Merge-on-disk `StatusBoard` and `mutate_bag`**: `StatusBoard.update` (`src/nightshift/status.py`) reads the latest on-disk `status.json` under the `status` lock before merging fields so a deck halt cannot clobber runner turn/check progress, and tolerates corrupt JSON files by falling back to clean defaults. `mutate_bag` (`src/nightshift/bag.py`) applies the same locked read-modify-write pattern to `bag.json`.
- **Fail-closed `bag_exit_code`**: `bag_exit_code` (`src/nightshift/bag.py`) returns explicit POSIX exit codes: `130` (interrupted), `3` (`main` touched), `1` (no targets), `2` (any target `error`, `skipped`, or `done` without verified zero `remaining_count`), and `0` only when all targets completed with zero remaining work. `_remaining_count_is_zero` treats `None` as zero for backwards compatibility with older bags, accepts `False` as 0 / rejects `True`, and rejects any non-int (such as strings, floats, dicts, or lists) instead of raising.

## Consequences

### Positive
- Eliminates lost updates and half-written JSON files between the runner, command deck, and CLI tools without introducing a database daemon.
- Corrupt state files degrade gracefully instead of bricking status polling or halt commands.
- Schedulers and scripts invoking `nightshift bag --run` receive reliable, non-crashing exit codes that never report `0` on malformed or incomplete target counts.

### Negative
- `fcntl.flock` is POSIX-specific (macOS/Linux) and is not portable to native Windows without a locking shim.
- Separate lock files (`status`, `bag`, `halt`, `forum`) avoid a global lock but require careful lock ordering whenever an operation touches more than one file.

## Alternatives considered

- **SQLite for runtime state**: Rejected for v0 (ADR 0004) in favor of plain inspectable JSON files under `~/.nightshift/`.
- **In-memory `StatusBoard` overwrites without on-disk merge**: Replaced in commit `96a87b98` because concurrent deck halt writes could erase runner progress.
- **Coercing `remaining_count` with `int()` in `bag_exit_code`**: Rejected in commit `850569dc` because malformed values (strings, floats, dicts) either raised unhandled exceptions or masked incomplete runs.

## Evidence

- `src/nightshift/forum.py` — `with_home_lock`, `atomic_write_json`, `_atomic_write_text`.
- `src/nightshift/status.py` — locked merge-on-disk `StatusBoard`, corrupt-JSON tolerance, `request_halt` / `halt_requested` under `halt` lock.
- `src/nightshift/bag.py` — `mutate_bag`, `acquire_bag`, `_remaining_count_is_zero`, `bag_exit_code`.
- `docs/architecture.md` — Locks section (`fcntl.LOCK_EX` + unique-temp `os.replace`).
- `tests/test_state_persistence.py`, `tests/test_bag_exit_code.py`.
- Commit `96a87b98` ("Status, bag, and halt files now merge under one lock so a deck halt cannot erase runner progress"), commit `850569dc` ("make bag_exit_code robust to malformed remaining_count", merged in `4c67a7a0`).

## Rationale

- Stated: status, bag, and halt files merge under one lock so a deck halt cannot erase runner progress; `_remaining_count_is_zero` rejects non-int or non-zero values instead of raising.
- (inferred) File-locked atomic JSON files keep the runtime zero-dependency and human-inspectable while providing the minimum concurrency safety needed by a local multi-actor daemon/CLI pair.
