# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Working rules

- Work on a branch, never directly on `main`.
- Run `.venv/bin/pytest -q` before every commit; never commit failing tests.
- Commit messages use conventional prefixes: `feat:`, `fix:`, `docs:`, `test:`, `chore:`.
- Never push unless the user explicitly says "push".
- Every new command needs tests using `FakeGh` and `fixed_clock`.

## What this is

`repo-pulse` is a Python (>=3.11) CLI built with Typer that reports on GitHub repositories. All GitHub data comes from shelling out to the `gh` CLI; there is no direct API client and no token handling. The `prs`, `releases` and `summary` commands exist so far. `issues` and `activity` are planned (see `docs/architecture.md`). `scripts/digest_bot.py` is a separate, local-only script that sends `summary --json` output to Claude via the Claude Agent SDK (optional `digest` extra; its tests in `tests/test_digest_bot.py` stub the SDK, so CI doesn't install it).

## Commands

There is no `uv`/`pipx`; use the plain venv in `.venv/`.

```sh
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'   # setup
.venv/bin/pytest -q                                          # all tests
.venv/bin/pytest tests/test_cli.py::test_prs_json_output     # single test
.venv/bin/pytest -k format_age                               # by keyword
.venv/bin/repo-pulse prs cli/cli --limit 5                   # run against a real repo
```

No linter or formatter is configured yet.

## Architecture

Request flow: `cli.py` → `reports/<name>.py` (repo resolved via `config.py`) → `gh.py` → `gh` subprocess → `models.py` → `metrics.py` / `render.py`. Mermaid diagrams of this live in `docs/architecture.md`. Keep the `prs` and `releases` sequence diagrams in sync if function or field names change.

- **`gh.py` is the only place that runs `gh`.** Everything goes through `run_gh(args, runner)`, which returns parsed JSON and converts every failure (missing binary, not logged in, non-zero exit, bad JSON) into `GhError` with a user-facing message. Commands must call `gh` via this function, never `subprocess` directly. Arguments are passed as a list (no `shell=True`).
- **One module per report.** Each report is `src/repo_pulse/reports/<name>.py` with a `register(app, *, runner, clock)` function. `create_app` registers every module listed in `REPORTS` in `reports/__init__.py` and passes in the injected `runner` and `clock`; `app = create_app()` uses the real `gh` and `utc_now`.
- **Repo resolution.** Every command takes `ctx: typer.Context` and starts with `repo = resolve_repo(ctx, repo)`. Priority: the `OWNER/REPO` argument, then `default_repo` from the TOML config (`config.py`), then `None` (gh uses the current directory's repo). The root callback stores an `AppState` on the context; the config file is only read when no argument was given. `create_app(config_override=...)` injects a `Config` and skips the file.
- **Shared code, not copies.** Command pieces (`RepoArg`, `JsonOpt`, `SinceOpt`, `AppState`, `resolve_repo`, `since_cutoff`, `fetch_or_exit`, `repo_title`) live in `reports/_common.py`; output (`render_report`, `age_fields`, `age_cell`) lives in `render.py`.
- Types used in a command's signature must be defined at module level, not inside `register()`: Typer resolves them against module globals.
- **`metrics.py` never reads the system clock**; functions take `now` explicitly. Any time-based logic must accept `now` so tests stay date-independent.
- **CLI error contract:** commands catch `GhError` (and `resolve_repo` catches `ConfigError`), print `error: <msg>` to stderr and `raise typer.Exit(1)`. No tracebacks reach the user.
- `--json` output is printed with plain `print`, not `rich`, so it stays machine-readable. Tables use `rich`.
- The `@app.callback()` in `create_app` exists to force subcommand mode; without it Typer would collapse a single-command app and `repo-pulse prs` would stop working.

## Tests

- Tests never hit the network. `tests/conftest.py` provides `FakeGh` (records `calls`, returns canned stdout/stderr/returncode, or raises), the `fake_gh` fixture (loaded from `tests/fixtures/pr_list.json`), and `fixed_clock` pinned to `NOW = 2026-01-15T12:00Z`.
- CLI tests invoke `create_app(runner=fake, clock=clock)` through `typer.testing.CliRunner` and assert on `result.output` (which includes stderr). To test config behavior, pass `config_override=Config(...)` or write a file under `tmp_path` and pass `--config`.
- An autouse fixture in `conftest.py` points `XDG_CONFIG_HOME` at a temp dir and clears `REPO_PULSE_CONFIG`, so no test ever reads the developer's real config. Don't remove it.
- A second autouse fixture, `_plain_output`, clears colour env vars (`GITHUB_ACTIONS`, `FORCE_COLOR`, …) and patches `typer.rich_utils.FORCE_TERMINAL`, which Typer sets at import time. Without it, output assertions fail in GitHub Actions because of ANSI codes. Don't remove it either.
- `.github/workflows/tests.yml` runs `.venv/bin/pytest -q` on every PR (Python 3.11 and 3.13).
- Fixture JSON mirrors real `gh --json` output, including edge cases: `author: null` (deleted user → `"ghost"`) and `reviewDecision: ""` (→ `None`).
