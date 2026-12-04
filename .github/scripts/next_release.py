"""Work out the next version from Conventional Commits and write its notes.

Tags look like ``v1.2.3`` or ``v1.2.3-RC4``. Only ``feat``, ``fix``, ``perf``
and breaking changes lead to a release. While the latest tag is a release
candidate, new changes produce the next candidate; ``--finalize`` turns that
candidate into the final version.

Writes ``release``, ``version``, ``tag`` and ``prerelease`` to
``$GITHUB_OUTPUT`` (or standard output).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

PATCH, MINOR, MAJOR = 1, 2, 3

_TAG = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-RC(\d+))?$")
_SUBJECT = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]*)\))?(?P<bang>!)?: (?P<text>.+)$")
_BREAKING_FOOTER = re.compile(r"^BREAKING[ -]CHANGE: ", re.MULTILINE)


class ReleaseError(Exception):
    """The requested release does not make sense for this history."""


@dataclass(frozen=True)
class Version:
    major: int
    minor: int
    patch: int
    rc: int | None = None

    @classmethod
    def parse(cls, tag: str) -> Version:
        match = _TAG.match(tag)
        if match is None:
            raise ValueError(f"not a version tag: {tag!r}")
        major, minor, patch, rc = match.groups()
        return cls(int(major), int(minor), int(patch), None if rc is None else int(rc))

    @property
    def base(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)

    @property
    def order(self) -> tuple[int, int, int, float]:
        # A final version sorts after all of its release candidates.
        return (*self.base, float("inf") if self.rc is None else self.rc)

    def bump(self, level: int) -> Version:
        if level == MAJOR:
            return Version(self.major + 1, 0, 0)
        if level == MINOR:
            return Version(self.major, self.minor + 1, 0)
        return Version(self.major, self.minor, self.patch + 1)

    def __str__(self) -> str:
        suffix = "" if self.rc is None else f"-RC{self.rc}"
        return f"{self.major}.{self.minor}.{self.patch}{suffix}"


@dataclass(frozen=True)
class Commit:
    sha: str
    subject: str
    body: str

    @property
    def breaking(self) -> bool:
        match = _SUBJECT.match(self.subject)
        return bool(match and match["bang"]) or bool(_BREAKING_FOOTER.search(self.body))

    @property
    def level(self) -> int:
        """How much this commit bumps the version; 0 means no release."""
        if self.breaking:
            return MAJOR
        match = _SUBJECT.match(self.subject)
        if match is None:
            return 0
        return {"feat": MINOR, "fix": PATCH, "perf": PATCH}.get(match["type"], 0)


def next_version(
    versions: Sequence[Version],
    since_latest: Sequence[Commit],
    since_final: Sequence[Commit],
    *,
    finalize: bool = False,
) -> Version | None:
    """The version to release now, or None when nothing calls for one."""
    latest = max(versions, key=lambda v: v.order, default=None)

    if finalize:
        if latest is None or latest.rc is None:
            raise ReleaseError("there is no release candidate to finalize")
        return Version(*latest.base)

    if max((c.level for c in since_latest), default=0) == 0:
        return None

    if latest is None:
        return Version(1, 0, 0)
    if latest.rc is None:
        return latest.bump(max(c.level for c in since_latest))

    finals = [v for v in versions if v.rc is None]
    if finals:
        last_final = max(finals, key=lambda v: v.order)
        wanted = last_final.bump(max(c.level for c in since_final))
        if wanted.base > latest.base:
            return Version(*wanted.base, rc=1)
    return Version(*latest.base, rc=latest.rc + 1)


def render_notes(commits: Sequence[Commit]) -> str:
    sections: dict[str, list[str]] = {
        "Breaking changes": [],
        "Features": [],
        "Bug fixes": [],
        "Performance": [],
    }
    for commit in commits:
        match = _SUBJECT.match(commit.subject)
        if commit.level == 0:
            continue
        text = match["text"] if match else commit.subject
        scope = f"**{match['scope']}:** " if match and match["scope"] else ""
        if commit.breaking:
            title = "Breaking changes"
        else:
            assert match is not None  # only breaking commits can lack a subject match
            title = {"feat": "Features", "fix": "Bug fixes", "perf": "Performance"}[match["type"]]
        sections[title].append(f"- {scope}{text} ({commit.sha[:7]})")

    blocks = [f"### {title}\n\n" + "\n".join(lines) for title, lines in sections.items() if lines]
    return "\n\n".join(blocks) + "\n" if blocks else "No user-facing changes.\n"


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, encoding="utf-8").stdout


def _tags(*args: str) -> list[str]:
    return [t for t in _git("tag", *args).split() if _TAG.match(t)]


def read_commits(since_tag: str | None, head: str = "HEAD") -> list[Commit]:
    """Commits after ``since_tag`` up to ``head``, oldest first, without merges."""
    revisions = head if since_tag is None else f"{since_tag}..{head}"
    log = _git("log", "--no-merges", "--reverse", "--format=%H%x00%s%x00%b%x1e", revisions)
    records = (r.lstrip("\n") for r in log.split("\x1e"))
    return [Commit(*r.split("\x00", 2)) for r in records if r]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--finalize", action="store_true")
    parser.add_argument("--notes-file", type=Path)
    args = parser.parse_args(argv)

    tags = {Version.parse(t): t for t in _tags("--merged", "HEAD")}
    latest = max(tags, key=lambda v: v.order, default=None)
    last_final = max((v for v in tags if v.rc is None), key=lambda v: v.order, default=None)
    latest_tag = None if latest is None else tags[latest]
    final_tag = None if last_final is None else tags[last_final]

    since_latest = read_commits(latest_tag)
    since_final = read_commits(final_tag)
    try:
        version = next_version(list(tags), since_latest, since_final, finalize=args.finalize)
    except ReleaseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    lines = ["release=false"]
    if version is not None:
        tag = f"v{version}"
        if tag in _tags("--list"):
            print(f"error: tag {tag} already exists outside this branch", file=sys.stderr)
            return 1
        lines = [
            "release=true",
            f"version={version}",
            f"tag={tag}",
            f"prerelease={'false' if version.rc is None else 'true'}",
        ]
        if args.notes_file is not None:
            # A final release sums up every candidate since the previous final one.
            previous = final_tag if version.rc is None else latest_tag
            notes = render_notes(since_final if version.rc is None else since_latest)
            repository = os.environ.get("GITHUB_REPOSITORY")
            if repository and previous:
                url = f"https://github.com/{repository}/compare/{previous}...{tag}"
                notes += f"\n**Full changelog:** {url}\n"
            args.notes_file.write_text(notes, encoding="utf-8")

    output = os.environ.get("GITHUB_OUTPUT")
    text = "\n".join(lines) + "\n"
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
