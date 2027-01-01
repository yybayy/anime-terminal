"""Opt-in updates for git checkouts and GitHub Releases version check for zipapp."""

import subprocess
from pathlib import Path

from . import __version__
from .core import session

REMOTE = "https://github.com/yybayy/anime-terminal.git"
RELEASES_API = "https://api.github.com/repos/yybayy/anime-terminal/releases/latest"


def update(root=None):
    root = root or Path(__file__).resolve().parent.parent
    if not (root / ".git").is_dir():
        raise ValueError(
            "Güncelleme için kaynak deposunu kullan. github.com/yybayy/anime-terminal"
        )

    def git(*args):
        return subprocess.run(
            ["git", *args],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        ).stdout.strip()

    if (
        git("remote", "get-url", "origin").removesuffix(".git")
        != REMOTE.removesuffix(".git")
        or git("branch", "--show-current") != "main"
        or git("status", "--porcelain")
    ):
        raise ValueError(
            "Güncelleme yalnızca değişiklik içermeyen resmi main kopyasında çalışır."
        )
    git("pull", "--ff-only", REMOTE, "main")
    print("Güncel •", git("rev-parse", "--short", "HEAD"))


def latest_release(timeout=8):
    """Query GitHub Releases API for the latest published tag and URL."""
    resp = session().get(
        RELEASES_API,
        headers={"Accept": "application/vnd.github+json"},
        timeout=(5, timeout),
    )
    if not resp.ok:
        raise ValueError(f"GitHub API HTTP {resp.status_code}")
    data = resp.json() or {}
    return {
        "tag": str(data.get("tag_name") or ""),
        "url": str(data.get("html_url") or ""),
        "assets": [
            {"name": a.get("name", ""), "url": a.get("browser_download_url", "")}
            for a in (data.get("assets") or [])
            if isinstance(a, dict)
        ],
    }


def check_for_updates(root=None):
    """Update a clean git checkout, or report latest GitHub Release for zipapp users."""
    root = root or Path(__file__).resolve().parent.parent
    if (root / ".git").is_dir():
        return update(root)
    info = latest_release()
    tag = info["tag"].lstrip("v")
    print(f"Current: {__version__} · Latest release: {info['tag'] or '?'}")
    if info["url"]:
        print(info["url"])
    return info
