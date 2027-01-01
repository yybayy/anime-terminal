"""External Turkish subtitle matcher and safe attacher for mpv & TV playback."""

import json
import re
import shutil
import time
from pathlib import Path

from .core import CACHE_DIR, EXT, get, norm, save_json
from .media import SUBS, episode_number, matching_subs

ANIMEKALESI_API = "https://api.github.com/repos/ewgsta/animekalesi/contents/altyazilar"
ANIMEKALESI_CACHE = CACHE_DIR / "animekalesi-v1.json"
ANIMEKALESI_TTL = 24 * 3600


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


def _animekalesi_index(force=False):
    cached = []
    try:
        if ANIMEKALESI_CACHE.is_file():
            cached = json.loads(ANIMEKALESI_CACHE.read_text(encoding="utf-8"))
            if (
                not force
                and cached
                and time.time() - ANIMEKALESI_CACHE.stat().st_mtime < ANIMEKALESI_TTL
            ):
                return cached
    except (OSError, ValueError, TypeError):
        cached = []
    data = get(
        ANIMEKALESI_API, headers={"Accept": "application/vnd.github+json"}
    ).json()
    entries = [
        {"name": item["name"], "url": item["url"]}
        for item in data
        if isinstance(item, dict) and item.get("type") == "dir" and item.get("name")
    ]
    if entries:
        try:
            save_json(ANIMEKALESI_CACHE, entries)
        except OSError:
            pass
    return entries or cached


def search_online_tr_subs(query, force=False):
    """Find best matching anime subtitle directory in ewgsta/animekalesi."""
    key = norm(query)
    if not key:
        return None
    entries = _animekalesi_index(force)
    exact = next((e for e in entries if norm(e["name"]) == key), None)
    if exact:
        return exact
    partial = [e for e in entries if key in norm(e["name"]) or norm(e["name"]) in key]
    if partial:
        partial.sort(key=lambda e: abs(len(norm(e["name"])) - len(key)))
        return partial[0]
    from difflib import SequenceMatcher

    scored = [
        (SequenceMatcher(None, key, norm(e["name"])).ratio(), e) for e in entries
    ]
    scored.sort(key=lambda kv: -kv[0])
    if scored and scored[0][0] >= 0.65:
        return scored[0][1]
    return None


def fetch_online_tr_subs(query, dest_folder, lang_tag="tr"):
    """Download Turkish subtitle files for ``query`` into ``dest_folder`` and match episodes."""
    match = search_online_tr_subs(query)
    if not match:
        return [], []
    dest_dir = Path(dest_folder).expanduser().absolute()
    if dest_dir.is_symlink():
        raise ValueError("Sembolik bağlantıya yazılamaz.")
    dest_dir.mkdir(parents=True, exist_ok=True)
    files = get(
        match["url"], headers={"Accept": "application/vnd.github+json"}
    ).json()
    downloaded = []
    for item in files:
        if not isinstance(item, dict) or item.get("type") != "file":
            continue
        name = item.get("name", "")
        dl_url = item.get("download_url", "")
        if not dl_url or Path(name).suffix.lower() not in SUBS:
            continue
        target = dest_dir / name
        if target.exists() or target.is_symlink():
            continue
        content = get(dl_url).content
        target.write_bytes(content)
        downloaded.append(target)
    attached = attach_folder_subs(dest_dir, lang_tag=lang_tag)
    return downloaded, attached
