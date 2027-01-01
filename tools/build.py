"""Package only application code. Runtime dependencies remain external."""

import shutil
import sys
import tempfile
import zipapp
from pathlib import Path


def build(target):
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(__file__).resolve().parents[1] / "animeterm"
        dst = Path(tmp) / "animeterm"
        dst.mkdir()
        shutil.copytree(src / "shaders", dst / "shaders")
        for module in src.glob("*.py"):
            shutil.copyfile(module, dst / module.name)
        zipapp.create_archive(
            tmp,
            target,
            interpreter="/usr/bin/env python3",
            main="animeterm.cli:main",
            compressed=True,
        )


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "anime.pyz")
