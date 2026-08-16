"""Human-readable labels for firmware mirror URLs.

GitHub/GitLab URLs are shown as "Github.com (owner/repo)" /
"Gitlab.com (owner/repo)"; anything else falls back to just the domain,
capitalized (e.g. "Scooterhacking.org").
"""

from __future__ import annotations

from urllib.parse import urlparse

_REPO_HOSTS = {
    "github.com": "Github.com",
    "gitlab.com": "Gitlab.com",
}


def format_source_label(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.lower().removeprefix("www.")

    repo_label = _REPO_HOSTS.get(host)
    if repo_label is not None:
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2:
            owner, repo = parts[0], parts[1]
            return f"{repo_label} ({owner}/{repo})"
        return repo_label

    if not host:
        return url
    return host[0].upper() + host[1:]
