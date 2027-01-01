"""Opt-in updates for an unmodified main checkout."""

import subprocess
from pathlib import Path

REMOTE = "https://github.com/yybayy/anime-terminal.git"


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
