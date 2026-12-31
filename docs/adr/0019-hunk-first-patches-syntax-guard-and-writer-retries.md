# ADR 0019: Hunk-first writer patches, syntax guard, and resilient retry on writer failures

Status: Accepted, retrospective, inferred 2026-12-23
Date: 2026-12-23
Owners: Nicolas Cravino / sw30labs

## Context

Local writer models (such as Spark DS4) frequently truncate JSON responses when asked to emit whole README-sized or large source files, and occasionally return non-JSON prose, hit HTTP timeouts, or write syntactically invalid Python. Treating any of those transient failures as fatal would abort an entire overnight run, while letting syntax-broken Python reach pytest or remain in the working tree wastes host turns and pollutes diffs.

## Decision

Bound and harden the writer edit protocol in `src/nightshift/llm.py` and `src/nightshift/graph.py`:

- **Hunk-first patches with full-file cap**: Prefer `patches[]` (exact unique `old` -> `new` substring replacements) for existing files and refuse oversized `files[]` entries above `MAX_FULL_FILE_CHARS` (8,000 chars) on existing files. If a `patches[]` entry targets a missing file, create the file with `new` instead of no-oping.
- **Truncation token bump**: On truncated writer output, allow retry with `WRITER_MAX_TOKENS_ON_TRUNCATE` (65,536 tokens, up from `WRITER_MAX_TOKENS = 32_768`).
- **Immediate `py_compile` tree guard**: After writing files, `LoopNodes.writer` compiles every written `.py` file with `py_compile`. Files with syntax errors are immediately reverted (tracked) or unlinked (untracked), and the compiler diagnostics are recorded in `compile_errors` and fed back to the writer on the next turn via `job_feedback`.
- **Resilient retry on writer transport/parse faults**: Writer `TimeoutError` and non-JSON replies are recorded as turn refusals/feedback and retried on the next turn rather than aborting the night; `critic_brief` freeze similarly retries malformed or empty responses (falling back to `reasoning_content` / `reasoning` when `message.content` is blank).

## Consequences

### Positive
- Large files can be edited reliably without blowing out completion token limits or truncating JSON payloads.
- Syntax-broken Python never pollutes the branch or misleads host check fingerprinting; the writer receives targeted compiler error feedback on the next turn.
- Transient local-LLM slowness or formatting slips do not kill an 8-hour unattended run.

### Negative
- Exact unique substring matching in `patches[]` fails when the model misquotes whitespace or targets a non-unique hunk, costing a retry turn.
- The syntax guard covers Python (`.py`) via `py_compile`; non-Python target repos rely on their host check command for syntax validation.

## Alternatives considered

- **Always emit full files in `files[]`**: Rejected in commit `41ecef38` because DS4 truncated README-sized JSON payloads.
- **Abort the night on writer timeout or non-JSON**: Rejected in commits `1b777f53` and `41ecef38` because local inference servers occasionally stall or emit prose around JSON.
- **Let pytest catch Python syntax errors**: Rejected in commit `f50ce9a4` in favor of immediate revert + `compile_errors` feedback so broken files are never left dirty or committed.

## Evidence

- `src/nightshift/llm.py` — `MAX_FULL_FILE_CHARS`, `WRITER_MAX_TOKENS`, `WRITER_MAX_TOKENS_ON_TRUNCATE`, `WRITER_SYSTEM`, `completion_text`, `parse_json_object`, `Writer` patch/file application and retry logic.
- `src/nightshift/graph.py` — `LoopNodes.writer` (`py_compile` syntax guard and revert/unlink), `job_feedback` (`compile_errors`, `writer_refused`, `critic_notes`).
- `tests/test_writer_patches.py`, `tests/test_writer_non_json.py`, `tests/test_writer_timeout.py`, `tests/test_tree_guard.py`, `tests/test_writer_feedback.py`, `tests/test_freeze_json.py`.
- Commit `41ecef38` ("Let the writer patch hunks instead of dumping whole files"), commit `57d10db6` ("writer: create missing paths instead of patches[] no-op"), commit `1b777f53` ("Retry writer timeouts"), commit `5beb9a19` ("Retry freeze when GLM returns empty content or non-JSON"), commit `f50ce9a4`.

## Rationale

- Stated: DS4 truncates README-sized JSON payloads; timeouts and non-JSON replies should retry next turn rather than kill the night; syntax errors revert tracked files and unlink untracked files.
- (inferred) Separating syntax validation from host test execution keeps the working tree clean and gives the writer faster, cleaner recovery feedback.
