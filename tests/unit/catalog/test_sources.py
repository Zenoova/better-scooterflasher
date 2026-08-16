from __future__ import annotations

import pytest

from scooterflasher.catalog.sources import format_source_label


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://github.com/scooterhacking/firmware/raw/main/m365/1.4.2.bin",
            "Github.com (scooterhacking/firmware)",
        ),
        (
            "https://www.github.com/someone/somerepo/blob/main/x.bin",
            "Github.com (someone/somerepo)",
        ),
        (
            "https://gitlab.com/some-group/some-project/-/raw/main/fw.bin",
            "Gitlab.com (some-group/some-project)",
        ),
        (
            "https://raw.githubusercontent.com/scooterhacking/firmware/master/m365/DRV/1.5.6.bin",
            "Github.com (scooterhacking/firmware)",
        ),
        ("https://scooterhacking.org/firmware/x.bin", "Scooterhacking.org"),
        ("https://example.com/x.bin", "Example.com"),
        ("https://www.example.com/x.bin", "Example.com"),
    ],
)
def test_format_source_label(url: str, expected: str) -> None:
    assert format_source_label(url) == expected


def test_github_root_with_no_repo_path_falls_back_to_host_label() -> None:
    assert format_source_label("https://github.com") == "Github.com"
