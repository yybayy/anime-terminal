#!/usr/bin/env bash
set -euo pipefail

REPO="https://github.com/yybayy/anime-terminal.git"
DEST="${HOME}/.local/bin/anime"
mkdir -p "$(dirname "$DEST")"

if command -v pipx >/dev/null 2>&1; then
    echo "Installing anime-terminal with pipx..."
    pipx install --force "git+${REPO}"
    echo "Installed! Run: anime"
    exit 0
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
echo "Cloning anime-terminal..."
git clone --depth=1 "$REPO" "$TMP/repo"
python3 -m pip install --user -r "$TMP/repo/requirements.txt"
python3 "$TMP/repo/tools/build.py" "$DEST"
chmod +x "$DEST"
echo "Installed to $DEST"
case ":${PATH}:" in
    *":${HOME}/.local/bin:"*) ;;
    *) echo "Note: add ${HOME}/.local/bin to your PATH." ;;
esac
echo "Run: anime"
