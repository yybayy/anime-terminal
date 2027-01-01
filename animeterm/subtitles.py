"""External Turkish subtitle matcher and safe attacher for mpv & TV playback."""

import re
import shutil
from pathlib import Path

from .core import EXT
from .media import SUBS, episode_number, matching_subs


def discover_external_subs(folder):
    """Return non-symlink subtitle files inside ``folder``."""
    folder = Path(folder)
    if not folder.is_dir() or folder.is_symlink():
        return []
    out = []
    for p in sorted(folder.iterdir(), key=lambda x: x.name.casefold()):
        if p.is_file() and not p.is_symlink() and p.suffix.lower() in SUBS:
            out.append(p)
    return out


def match_subtitle_to_video(video_path, candidate_paths):
    """Match the best external subtitle file to ``video_path`` by episode number."""
    video = Path(video_path)
    target_ep = episode_number(video.name)
    if not target_ep:
        return None
    already = set(matching_subs(video))
    exact_candidates = []
    for cand in candidate_paths:
        sub = Path(cand)
        if not sub.is_file() or sub.is_symlink() or sub.suffix.lower() not in SUBS:
            continue
        if sub.name in already:
            continue
        sub_ep = episode_number(sub.name)
        if sub_ep == target_ep:
            # Prefer Turkish-tagged subtitles when multiple match
            is_tr = bool(re.search(r"(?i)(?:[._ -]|^)(?:tr|tur|turkish)(?:[._ -]|$)", sub.stem))
            exact_candidates.append((0 if is_tr else 1, sub.name.casefold(), sub))
    if not exact_candidates:
        return None
    exact_candidates.sort(key=lambda item: (item[0], item[1]))
    return exact_candidates[0][2]


def attach_subtitle(video_path, sub_path, lang_tag="tr"):
    """Copy a matched subtitle beside ``video_path`` as ``<stem>.<lang_tag><ext>``.

    Never overwrites existing files and never follows symlinks.
    """
    video = Path(video_path)
    sub = Path(sub_path)
    if video.is_symlink() or not video.is_file() or video.suffix.lower() not in EXT:
        raise ValueError("Geçersiz video dosyası.")
    if sub.is_symlink() or not sub.is_file() or sub.suffix.lower() not in SUBS:
        raise ValueError("Geçersiz altyazı dosyası.")
    tag = re.sub(r"[^a-zA-Z0-9_-]", "", lang_tag) or "tr"
    dest = video.with_name(f"{video.stem}.{tag}{sub.suffix.lower()}")
    if dest.exists() or dest.is_symlink():
        raise ValueError(f"Altyazı zaten mevcut: {dest.name}")
    shutil.copy2(sub, dest)
    return dest


def attach_folder_subs(video_folder, search_folder=None, lang_tag="tr"):
    """Match loose subtitles in ``search_folder`` (defaults to ``video_folder``) to videos."""
    vdir = Path(video_folder).expanduser().absolute()
    sdir = Path(search_folder).expanduser().absolute() if search_folder else vdir
    if not vdir.is_dir() or vdir.is_symlink():
        raise ValueError("Geçerli bir video klasörü seç.")
    candidates = discover_external_subs(sdir)
    if not candidates:
        return []
    videos = sorted(
        p
        for p in vdir.iterdir()
        if p.is_file() and not p.is_symlink() and p.suffix.lower() in EXT
    )
    attached = []
    used = set()
    for video in videos:
        remaining = [c for c in candidates if c not in used]
        match = match_subtitle_to_video(video, remaining)
        if not match:
            continue
        try:
            dest = attach_subtitle(video, match, lang_tag=lang_tag)
            attached.append((video, dest))
            used.add(match)
        except ValueError:
            continue
    return attached
