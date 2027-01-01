"""Per-player Anime4K profile. Never rewrite the user's mpv or Haruna files."""

import json
import os
import re
import shutil
import subprocess
import tempfile
from importlib.resources import files
from pathlib import Path

from . import config as cfg_mod
from .core import CACHE_DIR, EXT
from .language import tr_text
from .storage import scan_usb

STAGES = (
    "Clamp_Highlights",
    "Restore_CNN_M",
    "Upscale_CNN_x2_M",
    "AutoDownscalePre_x2",
    "AutoDownscalePre_x4",
    "Upscale_CNN_x2_S",
)
LIGHT_STAGES = (
    "Clamp_Highlights",
    "Upscale_CNN_x2_S",
)
PROFILE_LEVELS = {
    "off": (),
    "light": LIGHT_STAGES,
    "balanced": STAGES,
    "high": STAGES,
}
HIGH_EXTRA = (
    "scale=ewa_lanczossharp",
    "cscale=ewa_lanczossharp",
    "dscale=mitchell",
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


def _toggle_lua(count, on_msg, off_msg, err_msg):
    on_lit = json.dumps(on_msg, ensure_ascii=False)
    off_lit = json.dumps(off_msg, ensure_ascii=False)
    err_lit = json.dumps(err_msg, ensure_ascii=False)
    return f"""local chain = mp.get_property_native('glsl-shaders') or {{}}
local function toggle(on)
    mp.set_property_native('glsl-shaders', on and chain or {{}})
    local current = mp.get_property_native('glsl-shaders') or {{}}
    local ok = #current == (on and {count} or 0)
    if ok and on then
        for i, path in ipairs(chain) do
            if current[i] ~= path then ok = false end
        end
    end
    mp.osd_message(ok and (on and {on_lit} or {off_lit}) or {err_lit}, 3)
end
mp.add_forced_key_binding('F2','anime-terminal-on',function() toggle(true) end)
mp.add_forced_key_binding('F3','anime-terminal-off',function() toggle(false) end)
"""


def _install_atomic(root, name, data):
    path = root / name
    if path.is_symlink():
        raise ValueError("Profil dosyası bir bağlantı.")
    if not path.exists() or path.read_bytes() != data:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=root, prefix=".prof-", suffix=".tmp", delete=False
        ) as tmp:
            tmp_name = tmp.name
            tmp.write(data)
        os.replace(tmp_name, path)
    return str(path.absolute())


def profile_args(root=None, *, level=None, hwdec=None, lang=None):
    cfg = cfg_mod.load()
    level = level if level is not None else cfg.get("anime4k", "balanced")
    if level not in PROFILE_LEVELS:
        level = "balanced"
    hwdec = hwdec if hwdec is not None else cfg.get("hwdec", "auto-safe")
    if hwdec not in cfg_mod.HWDEC_MODES:
        hwdec = "auto-safe"
    lang = lang if lang is not None else cfg.get("lang", "tr")

    stages = PROFILE_LEVELS[level]
    args = [
        "--hwdec=" + hwdec,
        *["--" + v for v in PROFILE],
    ]
    if level == "high":
        args.extend("--" + v for v in HIGH_EXTRA)
    if not stages:
        return args

    root = Path(root) if root is not None else CACHE_DIR / "anime4k-v4"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    chain = []
    for stage in stages:
        name = "Anime4K_" + stage + ".glsl"
        data = files("animeterm").joinpath("shaders").joinpath(name).read_bytes()
        chain.append(_install_atomic(root, name, data))
    lua_src = _toggle_lua(
        len(chain),
        tr_text(lang, "osd_4k_on"),
        tr_text(lang, "osd_4k_off"),
        tr_text(lang, "osd_4k_err"),
    )
    script = _install_atomic(root, "anime_terminal.lua", lua_src.encode("utf-8"))
    args.extend(
        [
            "--glsl-shaders=" + os.pathsep.join(chain),
            "--script=" + script,
        ]
    )
    return args


def play(path, enhance=True, *, following=(), watch=None):
    exe = shutil.which("mpv")
    if not exe:
        raise ValueError("mpv bulunamadı. mpv kurup PATH'e ekle.")
    if path.is_symlink() or not path.is_file() or path.suffix.lower() not in EXT:
        raise ValueError("Video bulunamadı. USB bağlantısını kontrol et.")
    cfg = cfg_mod.load()
    level = cfg.get("anime4k", "balanced")
    args = (
        profile_args(level=level, hwdec=cfg.get("hwdec"), lang=cfg.get("lang"))
        if enhance and level != "off"
        else []
    )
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
        opts, manifest = watch.prepare(
            paths, save_err=tr_text(cfg.get("lang", "tr"), "osd_save_err")
        )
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
