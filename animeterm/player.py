"""Per-player Anime4K profile. Never rewrite the user's mpv or Haruna files."""

import json
import os
import re
import shutil
import subprocess
import sys
from importlib.resources import files
from pathlib import Path

from .core import CACHE_DIR, EXT
from .storage import scan_usb

STAGES = (
    "Clamp_Highlights",
    "Restore_CNN_M",
    "Upscale_CNN_x2_M",
    "AutoDownscalePre_x2",
    "AutoDownscalePre_x4",
    "Upscale_CNN_x2_S",
)
PROFILE = (
    "hwdec-codecs=all",
    "deband=yes",
    "deband-iterations=2",
    "deband-threshold=35",
    "audio-channels=stereo",
    "audio-normalize-downmix=no",
    "audio-pitch-correction=yes",
    "volume-max=100",
    "alang=jpn,ja,eng,en",
    "slang=tur,tr,eng,en",
    "sub-auto=fuzzy",
    "sub-ass-override=no",
)

TOGGLE = """local chain = mp.get_property_native('glsl-shaders') or {}
local function toggle(on)
    mp.set_property_native('glsl-shaders', on and chain or {})
    local current = mp.get_property_native('glsl-shaders') or {}
    local ok = #current == (on and 6 or 0)
    if ok and on then
        for i, path in ipairs(chain) do
            if current[i] ~= path then ok = false end
        end
    end
    mp.osd_message(ok and (on and '4K aktif' or '4K kapali') or 'Anime4K kontrol edilemedi', 3)
end
mp.add_forced_key_binding('F2','anime-terminal-on',function() toggle(true) end)
mp.add_forced_key_binding('F3','anime-terminal-off',function() toggle(false) end)
"""


def profile_args(root=None):
    root = root or CACHE_DIR / "anime4k-v4"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)

    def install(name, data):
        path = root / name
        if path.is_symlink():
            raise ValueError("Profil dosyası bir bağlantı.")
        if not path.exists() or path.read_bytes() != data:
            tmp = path.with_suffix(".tmp")
            with tmp.open("xb") as out:
                out.write(data)
            tmp.replace(path)
        return str(path.absolute())

    chain = []
    for stage in STAGES:
        name = "Anime4K_" + stage + ".glsl"
        chain.append(
            install(
                name, files("animeterm").joinpath("shaders").joinpath(name).read_bytes()
            )
        )
    script = install("anime_terminal.lua", TOGGLE.encode())
    accel = "vaapi" if sys.platform.startswith("linux") else "auto-safe"
    return [
        "--hwdec=" + accel,
        *["--" + v for v in PROFILE],
        "--glsl-shaders=" + os.pathsep.join(chain),
        "--script=" + script,
    ]


def play(path, enhance=True, *, following=(), watch=None):
    exe = shutil.which("mpv")
    if not exe:
        raise ValueError("mpv bulunamadı. mpv kurup PATH'e ekle.")
    if path.is_symlink() or not path.is_file() or path.suffix.lower() not in EXT:
        raise ValueError("Video bulunamadı. USB bağlantısını kontrol et.")
    args = profile_args() if enhance else []
    env = None
    manifest = None
    if watch:
        paths = [path] + [
            p
            for p in following
            if p.parent == path.parent
            and p.suffix.lower() in EXT
            and not p.is_symlink()
            and p.is_file()
        ]
        opts, manifest = watch.prepare(paths)
        args.extend(opts)
        env = dict(os.environ, ANIME_TERMINAL_SESSION=str(manifest.absolute()))
    try:
        return subprocess.Popen(
            [exe, "--no-terminal", "--no-ytdl", *args, "--", str(path.absolute())],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
        )
    except OSError:
        if manifest:
            manifest.unlink(missing_ok=True)
        raise


def order(p):
    return [
        int(s) if s.isdecimal() else s.casefold() for s in re.split(r"(\d+)", p.name)
    ]


def library(root, history, drives=None):
    """Index download folders and mounted USB video directories, never follow symlinks."""
    if drives is None:
        try:
            drives = scan_usb()
        except (OSError, subprocess.SubprocessError, ValueError):
            drives = []
    mounts = {Path(d.mount): d for d in drives if d.mount and not d.boot}
    roots = {root: 4}
    for mount in mounts:
        roots[mount / "Anime"] = 4
        roots[mount] = 1
    for row in history:
        if row["state"] != "done":
            continue
        folder = Path(row["folder"])
        if row["drive"]:
            device = json.loads(row["drive"])
            stick = mounts.get(Path(device["mount"]))
            if not stick or stick.uuid != device["uuid"]:
                continue
        roots.setdefault(folder, 0)
    found = {}

    def walk(folder, depth):
        try:
            if folder.is_symlink() or not folder.is_dir():
                return
            videos = []
            for p in folder.iterdir():
                if p.name.startswith(".") or p.is_symlink():
                    continue
                if p.is_dir():
                    if (
                        depth
                        and p not in roots
                        and p.name not in ("System Volume Information", "$RECYCLE.BIN")
                    ):
                        walk(p, depth - 1)
                elif p.suffix.lower() in EXT and p.is_file() and p.stat().st_size:
                    videos.append(p)
            if videos:
                found[folder] = sorted(videos, key=order)
        except OSError:
            return

    for folder, depth in roots.items():
        walk(folder, depth)
    return dict(sorted(found.items(), key=lambda item: order(item[0])))
