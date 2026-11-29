from __future__ import annotations

import json
from datetime import timedelta

import pytest
from typer.testing import CliRunner

from repo_pulse.cli import create_app
from tests.conftest import NOW, FakeGh

runner = CliRunner()


def invoke(fake: FakeGh, clock, *args: str):
    return runner.invoke(create_app(runner=fake, clock=clock), list(args))


def test_prs_table_shows_rows_with_ages_from_fixed_clock(fake_gh, fixed_clock) -> None:
    result = invoke(fake_gh, fixed_clock, "prs", "acme/widgets")
    assert result.exit_code == 0, result.output
    out = result.output
    for expected in ("42", "alice", "2d", "approved",
                     "41", "bob", "3h", "review required",
                     "40", "ghost", "6w"):
        assert expected in out


def test_ages_follow_the_clock_not_the_calendar(fake_gh) -> None:
    # Same data, clock moved forward 30 days: #41 (3h old at NOW) becomes 4w.
    later = lambda: NOW + timedelta(days=30)  # noqa: E731
    result = invoke(fake_gh, later, "prs", "acme/widgets", "--json")
    ages = {row["number"]: row["age"] for row in json.loads(result.output)}
    assert ages == {42: "4w", 41: "4w", 40: "10w"}


def test_prs_json_output(fake_gh, fixed_clock) -> None:
    result = invoke(fake_gh, fixed_clock, "prs", "acme/widgets", "--json")
    assert result.exit_code == 0, result.output
    rows = json.loads(result.output)
    assert rows[0] == {
        "number": 42,
        "title": "Add retry to fetcher",
        "author": "alice",
        "created_at": "2026-01-13T12:00:00+00:00",
        "age_seconds": 2 * 24 * 3600,
        "age": "2d",
        "review_decision": "APPROVED",
        "url": "https://github.com/acme/widgets/pull/42",
    }
    assert rows[2]["author"] == "ghost"
    assert rows[2]["review_decision"] is None


def test_prs_passes_options_to_gh(fake_gh, fixed_clock) -> None:
    result = invoke(fake_gh, fixed_clock, "prs", "acme/widgets", "--state", "merged", "--limit", "3")
    assert result.exit_code == 0, result.output
    call = fake_gh.calls[0]
    assert call[call.index("--state") + 1] == "merged"
    assert call[call.index("--limit") + 1] == "3"


def test_prs_defaults_to_current_repo(fake_gh, fixed_clock) -> None:
    result = invoke(fake_gh, fixed_clock, "prs")
    assert result.exit_code == 0, result.output
    assert "--repo" not in fake_gh.calls[0]


def test_prs_empty_list(fixed_clock) -> None:
    result = invoke(FakeGh(stdout="[]"), fixed_clock, "prs", "acme/widgets")
    assert result.exit_code == 0
    assert "No pull requests found" in result.output


def test_prs_rejects_invalid_state(fake_gh, fixed_clock) -> None:
    result = invoke(fake_gh, fixed_clock, "prs", "acme/widgets", "--state", "bogus")
    assert result.exit_code != 0
    assert fake_gh.calls == []


def test_prs_rejects_zero_limit(fake_gh, fixed_clock) -> None:
    result = invoke(fake_gh, fixed_clock, "prs", "acme/widgets", "--limit", "0")
    assert result.exit_code != 0
    assert fake_gh.calls == []


def test_prs_gh_failure_exits_1_with_clean_message(fixed_clock) -> None:
    fake = FakeGh(returncode=1, stderr="GraphQL: Could not resolve to a Repository with the name 'acme/nope'.")
    result = invoke(fake, fixed_clock, "prs", "acme/nope")
    assert result.exit_code == 1
    assert "error: gh failed: GraphQL: Could not resolve" in result.output
    assert "Traceback" not in result.output


def test_prs_gh_not_installed(fixed_clock) -> None:
    result = invoke(FakeGh(raises=FileNotFoundError()), fixed_clock, "prs", "acme/widgets")
    assert result.exit_code == 1
    assert "gh CLI was not found" in result.output


def test_version_flag_prints_version_without_calling_gh(fake_gh, fixed_clock) -> None:
    from importlib.metadata import version

    from repo_pulse import __version__

    result = invoke(fake_gh, fixed_clock, "--version")
    assert result.exit_code == 0, result.output
    assert result.output.strip() == f"repo-pulse {__version__}"
    assert fake_gh.calls == []
    # Guard against __init__.py drifting from pyproject.toml.
    assert __version__ == version("repo-pulse")


def test_releases_table_shows_tags_ages_and_status(fake_gh_releases, fixed_clock) -> None:
    result = invoke(fake_gh_releases, fixed_clock, "releases", "acme/widgets")
    assert result.exit_code == 0, result.output
    out = result.output
    for expected in ("v2.2.0", "30m", "draft",
                     "v2.2.0-rc.1", "5h", "pre-release",
                     "v2.1.0", "Widgets 2.1.0", "3d", "latest",
                     "v1.0.0", "1y"):
        assert expected in out


def test_releases_json_output(fake_gh_releases, fixed_clock) -> None:
    result = invoke(fake_gh_releases, fixed_clock, "releases", "acme/widgets", "--json")
    assert result.exit_code == 0, result.output
    rows = json.loads(result.output)
    assert rows[2] == {
        "tag": "v2.1.0",
        "name": "Widgets 2.1.0",
        "published_at": "2026-01-12T12:00:00+00:00",
        "created_at": "2026-01-12T11:00:00+00:00",
        "age_seconds": 3 * 24 * 3600,
        "age": "3d",
        "is_latest": True,
        "is_prerelease": False,
        "is_draft": False,
    }
    # Draft: no publish time, age falls back to creation time.
    assert rows[0]["published_at"] is None
    assert rows[0]["age"] == "30m"
    # Pre-release created without a title.
    assert rows[1]["name"] is None


def test_releases_passes_limit_and_defaults_to_current_repo(fake_gh_releases, fixed_clock) -> None:
    result = invoke(fake_gh_releases, fixed_clock, "releases", "--limit", "3")
    assert result.exit_code == 0, result.output
    call = fake_gh_releases.calls[0]
    assert call[call.index("--limit") + 1] == "3"
    assert "--repo" not in call


def test_releases_default_limit_is_10(fake_gh_releases, fixed_clock) -> None:
    invoke(fake_gh_releases, fixed_clock, "releases", "acme/widgets")
    call = fake_gh_releases.calls[0]
    assert call[call.index("--limit") + 1] == "10"


def test_releases_rejects_zero_limit(fake_gh_releases, fixed_clock) -> None:
    result = invoke(fake_gh_releases, fixed_clock, "releases", "acme/widgets", "--limit", "0")
    assert result.exit_code != 0
    assert fake_gh_releases.calls == []


def test_releases_empty_list(fixed_clock) -> None:
    result = invoke(FakeGh(stdout="[]"), fixed_clock, "releases", "acme/widgets")
    assert result.exit_code == 0
    assert "No releases found" in result.output


def test_releases_gh_failure_exits_1_with_clean_message(fixed_clock) -> None:
    fake = FakeGh(returncode=1, stderr="GraphQL: Could not resolve to a Repository with the name 'acme/nope'.")
    result = invoke(fake, fixed_clock, "releases", "acme/nope")
    assert result.exit_code == 1
    assert "error: gh failed: GraphQL: Could not resolve" in result.output
    assert "Traceback" not in result.output


# --- --since -------------------------------------------------------------------
# Fixture PRs relative to NOW: #42 is 2d old, #41 is 3h old, #40 is 45d old.
# Fixture releases: v2.2.0 (draft, 30m), v2.2.0-rc.1 (5h), v2.1.0 (3d), v1.0.0 (~1y).


def test_prs_since_searches_on_github_and_trims_locally(fake_gh, fixed_clock) -> None:
    result = invoke(fake_gh, fixed_clock, "prs", "acme/widgets", "--since", "7d", "--json")
    assert result.exit_code == 0, result.output
    call = fake_gh.calls[0]
    assert call[call.index("--search") + 1] == "created:>=2026-01-08"
    # FakeGh ignores --search, so the 45-day-old PR proves our own filter runs too.
    assert [pr["number"] for pr in json.loads(result.output)] == [42, 41]


def test_prs_since_finer_than_a_day_is_exact(fake_gh, fixed_clock) -> None:
    result = invoke(fake_gh, fixed_clock, "prs", "acme/widgets", "--since", "12h", "--json")
    assert result.exit_code == 0, result.output
    call = fake_gh.calls[0]
    assert call[call.index("--search") + 1] == "created:>=2026-01-15"
    assert [pr["number"] for pr in json.loads(result.output)] == [41]


def test_releases_since_drops_older_releases(fake_gh_releases, fixed_clock) -> None:
    result = invoke(
        fake_gh_releases, fixed_clock, "releases", "acme/widgets", "--since", "2026-01-13", "--json"
    )
    assert result.exit_code == 0, result.output
    assert [r["tag"] for r in json.loads(result.output)] == ["v2.2.0", "v2.2.0-rc.1"]
    assert "--search" not in fake_gh_releases.calls[0]


def test_prs_since_with_offset_searches_from_the_utc_date(fake_gh, fixed_clock) -> None:
    # 05:00 at UTC+05:30 on the 15th is 23:30 UTC on the 14th.
    result = invoke(
        fake_gh, fixed_clock, "prs", "acme/widgets", "--since", "2026-01-15T05:00+05:30", "--json"
    )
    assert result.exit_code == 0, result.output
    call = fake_gh.calls[0]
    assert call[call.index("--search") + 1] == "created:>=2026-01-14"
    # #42 (2026-01-13T12:00Z) is before the cutoff; only #41 (2026-01-15T09:00Z) is after.
    assert [pr["number"] for pr in json.loads(result.output)] == [41]


def _release(tag: str, created: str, published: str) -> dict:
    return {
        "tagName": tag, "name": tag, "createdAt": created, "publishedAt": published,
        "isLatest": False, "isPrerelease": False, "isDraft": False,
    }


def test_releases_since_checks_every_release_not_just_up_to_the_first_old_one(fixed_clock) -> None:
    # gh orders by creation date, so a release created long ago but published
    # recently can come after an old one. It must still be kept.
    fake = FakeGh(stdout=json.dumps([
        _release("v3.0.0", "2026-01-14T10:00:00Z", "2026-01-14T10:00:00Z"),  # new
        _release("v2.0.0", "2025-06-01T10:00:00Z", "2025-06-01T10:00:00Z"),  # old
        _release("v2.5.0", "2025-01-01T10:00:00Z", "2026-01-15T10:00:00Z"),  # old draft, published today
    ]))
    result = invoke(fake, fixed_clock, "releases", "acme/widgets", "--since", "7d", "--json")
    assert result.exit_code == 0, result.output
    assert [r["tag"] for r in json.loads(result.output)] == ["v3.0.0", "v2.5.0"]


def test_since_title_shows_in_empty_message(fake_gh_releases, fixed_clock) -> None:
    result = invoke(fake_gh_releases, fixed_clock, "releases", "acme/widgets", "--since", "10m")
    assert result.exit_code == 0, result.output
    assert "No releases found (acme/widgets: latest releases since 10m)." in result.output


def test_since_title_shows_in_table(fake_gh, fixed_clock) -> None:
    result = invoke(fake_gh, fixed_clock, "prs", "acme/widgets", "--since", "7d")
    assert result.exit_code == 0, result.output
    assert "open pull requests since 7d" in result.output


@pytest.mark.parametrize("command", ["prs", "releases", "summary"])
@pytest.mark.parametrize("value", ["soon", "0d", "2026-13-01", "3000y"])
def test_invalid_since_is_a_usage_error_before_gh_runs(command, value, fixed_clock) -> None:
    fake = FakeGh()
    result = invoke(fake, fixed_clock, command, "acme/widgets", "--since", value)
    assert result.exit_code == 2
    assert "Invalid value for '--since'" in result.output
    assert "Traceback" not in result.output
    assert fake.calls == []


# --- GitHub text is shown literally, never parsed as rich markup ---------------

MARKUP_TITLE = "Fix [/bold] closing tag"  # an unmatched closing tag made rich raise MarkupError


def test_prs_table_shows_markup_in_a_title_literally(fixed_clock) -> None:
    prs = [{"number": 7, "title": MARKUP_TITLE, "author": {"login": "[b]mallory"},
            "createdAt": "2026-01-15T09:00:00Z", "reviewDecision": "",
            "url": "https://github.com/acme/widgets/pull/7"}]
    result = invoke(FakeGh(stdout=json.dumps(prs)), fixed_clock, "prs", "acme/widgets")
    assert result.exit_code == 0, result.output
    assert MARKUP_TITLE in result.output
    assert "[b]mallory" in result.output


def test_releases_table_shows_markup_in_a_name_literally(fixed_clock) -> None:
    releases = [{"tagName": "v1.0.0[/i]", "name": MARKUP_TITLE,
                 "createdAt": "2026-01-15T09:00:00Z", "publishedAt": "2026-01-15T09:00:00Z",
                 "isLatest": True, "isPrerelease": False, "isDraft": False}]
    result = invoke(FakeGh(stdout=json.dumps(releases)), fixed_clock, "releases", "acme/widgets")
    assert result.exit_code == 0, result.output
    assert MARKUP_TITLE in result.output
    assert "v1.0.0[/i]" in result.output
