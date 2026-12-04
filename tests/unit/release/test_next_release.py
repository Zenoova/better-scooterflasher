"""The release workflow's version logic (.github/scripts/next_release.py)."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).parents[3] / ".github" / "scripts" / "next_release.py"
_spec = importlib.util.spec_from_file_location("next_release", _SCRIPT)
assert _spec is not None and _spec.loader is not None
release = importlib.util.module_from_spec(_spec)
sys.modules["next_release"] = release
_spec.loader.exec_module(release)


def _commits(*subjects: str) -> list:
    return [release.Commit(sha=f"{i:07d}", subject=s, body="") for i, s in enumerate(subjects)]


def _next(tags: list[str], since_latest: list, since_final: list | None = None, **kwargs):
    return release.next_version(
        [release.Version.parse(t) for t in tags],
        since_latest,
        since_latest if since_final is None else since_final,
        **kwargs,
    )


@pytest.mark.parametrize(
    "subject",
    ["docs: x", "chore: x", "ci: x", "test: x", "refactor: x", "Merge branch 'main'"],
)
def test_commits_without_a_user_facing_change_release_nothing(subject: str) -> None:
    assert _next(["v1.0.0"], _commits(subject)) is None


@pytest.mark.parametrize(
    ("subject", "expected"),
    [
        ("fix: x", "1.2.4"),
        ("perf(cli): x", "1.2.4"),
        ("feat(gui): x", "1.3.0"),
        ("feat!: x", "2.0.0"),
        ("refactor(cli)!: x", "2.0.0"),
    ],
)
def test_bump_after_a_final_version(subject: str, expected: str) -> None:
    assert str(_next(["v1.2.3"], _commits(subject))) == expected


def test_breaking_change_footer_is_a_major_bump() -> None:
    commit = release.Commit(sha="abc", subject="fix: x", body="BREAKING CHANGE: gone")
    assert str(_next(["v1.2.3"], [commit])) == "2.0.0"


def test_release_candidates_increment_while_no_final_version_exists() -> None:
    tags = ["v1.0.0-RC1", "v1.0.0-RC2"]
    assert str(_next(tags, _commits("feat!: x"))) == "1.0.0-RC3"
    assert _next(tags, _commits("docs: x")) is None


def test_release_candidates_are_ordered_numerically() -> None:
    tags = ["v1.0.0-RC10", "v1.0.0-RC9"]
    assert str(_next(tags, _commits("fix: x"))) == "1.0.0-RC11"


def test_finalize_drops_the_release_candidate_suffix_without_new_commits() -> None:
    assert str(_next(["v1.0.0-RC2"], [], finalize=True)) == "1.0.0"


def test_finalize_without_a_release_candidate_is_an_error() -> None:
    with pytest.raises(release.ReleaseError):
        _next(["v1.0.0"], _commits("fix: x"), finalize=True)


def test_a_bigger_change_during_a_later_candidate_cycle_restarts_at_rc1() -> None:
    result = _next(
        ["v1.0.0", "v1.0.1-RC1"],
        _commits("feat: x"),
        _commits("fix: y", "feat: x"),
    )
    assert str(result) == "1.1.0-RC1"


def test_notes_group_changes_and_leave_out_the_rest() -> None:
    notes = release.render_notes(
        _commits("feat(gui): add tab", "fix: crash", "docs: readme", "feat!: drop flag")
    )
    assert "### Breaking changes\n\n- drop flag" in notes
    assert "### Features\n\n- **gui:** add tab (0000000)" in notes
    assert "### Bug fixes\n\n- crash (0000001)" in notes
    assert "readme" not in notes


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def test_main_reads_tags_and_commits_from_the_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def commit(message: str) -> None:
        _git(tmp_path, "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-m", message)

    _git(tmp_path, "init")
    commit("feat: first")
    _git(tmp_path, "-c", "tag.gpgsign=false", "tag", "v1.0.0-RC1")
    commit("docs: nothing to release")

    output = tmp_path / "github-output"
    notes = tmp_path / "notes.md"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)

    assert release.main(["--notes-file", str(notes)]) == 0
    assert output.read_text() == "release=false\n"

    output.unlink()
    commit("fix: second")
    assert release.main(["--notes-file", str(notes)]) == 0
    assert output.read_text() == (
        "release=true\nversion=1.0.0-RC2\ntag=v1.0.0-RC2\nprerelease=true\n"
    )
    assert "second" in notes.read_text()
    assert "first" not in notes.read_text()
