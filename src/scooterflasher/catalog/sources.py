"""Human-readable labels for firmware mirror URLs.

GitHub/GitLab URLs are shown as "Github.com (owner/repo)" /
"Gitlab.com (owner/repo)"; anything else falls back to just the domain,
capitalized (e.g. "Scooterhacking.org").
"""

from __future__ import annotations

from urllib.parse import urlparse

# host -> (display label, index of the path segment the owner/repo pair starts at)
_REPO_HOSTS = {
    "github.com": ("Github.com", 0),
    "gitlab.com": ("Gitlab.com", 0),
    # raw.githubusercontent.com/<owner>/<repo>/<branch>/<path...> - same owner/repo,
    # just one host over from github.com itself.
    "raw.githubusercontent.com": ("Github.com", 0),
}


def format_source_label(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.lower().removeprefix("www.")

    repo_host = _REPO_HOSTS.get(host)
    if repo_host is not None:
        repo_label, start = repo_host
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= start + 2:
            owner, repo = parts[start], parts[start + 1]
            return f"{repo_label} ({owner}/{repo})"
        return repo_label

    if not host:
        return url
    return host[0].upper() + host[1:]
