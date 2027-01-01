"""Package only application code. Runtime dependencies remain external."""

import shutil
import sys
import tempfile
import zipapp
from pathlib import Path


def _copy_pkg(src, dst):
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.name == "__pycache__":
            continue
        if item.is_dir():
            _copy_pkg(item, dst / item.name)
        elif item.suffix in (".py", ".glsl"):
            shutil.copyfile(item, dst / item.name)


def build(target):
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(__file__).resolve().parents[1] / "animeterm"
        dst = Path(tmp) / "animeterm"
        _copy_pkg(src, dst)
        zipapp.create_archive(
            tmp,
            target,
            interpreter="/usr/bin/env python3",
            main="animeterm.cli:main",
            compressed=True,
        )


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "anime.pyz")
