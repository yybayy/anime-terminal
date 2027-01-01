"""TürkAnime Arşivi static catalog adapter (6,100+ Turkish-subtitled anime).

Uses direct downloadable mirrors (Mail.ru up to 1080p MP4 with HTTP 206 Range,
Google Drive direct files, and Yandex Disk public links).
"""

import json
import re
import time

from .core import (
    CACHE_DIR,
    ERRORS,
    TURKANIME,
    Anime,
    Video,
    clean,
    filename,
    get,
    save_json,
    sort_videos,
)

TURKANIME_BASE = "https://raw.githubusercontent.com/Berke-aras/turkanime-arsiv/main/kaynak/"
TURKANIME_INDEX = TURKANIME_BASE + "data.js"
TURKANIME_CACHE = CACHE_DIR / "turkanime-v1.json"
TURKANIME_TTL = 24 * 3600

SUPPORTED_PLAYERS = {
    "MAIL": ("Mail.ru", 0),
    "GDRIVE": ("Google Drive", 1),
    "YADISK": ("Yandex Disk", 2),
}


def parse_index(text):
    """Parse INDEX JSON array from kaynak/data.js into Anime objects."""
    m = re.search(r"/\*INDEX_START\*/(\[.*\])/\*INDEX_END\*/", text, re.S)
    if not m:
        raise ValueError("TürkAnime dizini okunamadı.")
    raw = json.loads(m.group(1))
    rows = []
    for item in raw:
        if not isinstance(item, list) or len(item) < 2:
            continue
        slug = clean(item[0])
        title = clean(item[1])
        if not slug or not title or not re.fullmatch(r"[A-Za-z0-9._-]+", slug):
            continue
        ep_count = int(item[2]) if len(item) > 2 and str(item[2]).isdigit() else 0
        rows.append(
            Anime(
                title=title,
                alt="",
                terms=slug.replace("-", " "),
                count=f"{ep_count} Bölüm" if ep_count else "",
                url=f"{TURKANIME}{slug}.js",
                kind="TR Arşiv",
                state="TürkAnime Arşivi",
                sub="TR",
                genres="Mail.ru · Drive · Yandex",
            )
        )
    return rows


def turkanime_catalog(force=False):
    cached = []
    try:
        if TURKANIME_CACHE.is_file():
            cached = [
                Anime(**d)
                for d in json.loads(TURKANIME_CACHE.read_text(encoding="utf-8"))
            ]
            if not force and cached and time.time() - TURKANIME_CACHE.stat().st_mtime < TURKANIME_TTL:
                return cached, ""
    except (OSError, ValueError, TypeError):
        cached = []
    try:
        text = get(TURKANIME_INDEX).content.decode("utf-8", errors="replace")
        rows = parse_index(text)
        if not rows:
            raise ValueError("Empty TürkAnime index")
    except ERRORS:
        return cached, "TürkAnime Arşivi çevrimdışı" if not cached else ""
    try:
        from dataclasses import asdict

        save_json(TURKANIME_CACHE, [asdict(a) for a in rows])
    except OSError:
        pass
    return rows, ""


def _parse_episodes_js(text):
    m = re.search(r"window\.__TKA__\[[^\]]+\]\s*=\s*(\[.*\])\s*;?\s*$", text, re.S)
    if not m:
        raise ValueError("Bölüm listesi okunamadı.")
    data = json.loads(m.group(1))
    return data if isinstance(data, list) else []


def _extract_direct_url(player_key, url):
    if not isinstance(url, str):
        return None
    url = url.strip()
    if player_key == "MAIL" and url.startswith("https://my.mail.ru/"):
        return url
    if player_key == "GDRIVE":
        m = re.search(r"drive\.google\.com/file/d/([A-Za-z0-9_-]+)", url)
        if m:
            return f"https://drive.google.com/uc?export=download&id={m.group(1)}"
        if "drive.google.com/uc?" in url:
            return url
    if player_key == "YADISK" and url.startswith("https://yadi.sk/"):
        return url
    return None


def turkanime_sources(anime):
    base_url = anime.url.split("#", 1)[0]
    text = get(base_url).content.decode("utf-8", errors="replace")
    eps = _parse_episodes_js(text)
    grouped = {}
    for ep in eps:
        ep_no = ep.get("no")
        for lk in ep.get("links") or []:
            if not isinstance(lk, dict):
                continue
            pkey = str(lk.get("player") or "").upper()
            if pkey not in SUPPORTED_PLAYERS:
                continue
            direct = _extract_direct_url(pkey, lk.get("url"))
            if not direct:
                continue
            fansub = clean(lk.get("fansub") or "Genel") or "Genel"
            gkey = (pkey, fansub)
            grouped.setdefault(gkey, set()).add(ep_no)
    if not grouped:
        raise ValueError("Bu seride desteklenen doğrudan indirme bağlantısı bulunamadı.")
    # Sort by most episodes first, then Mail.ru -> Google Drive -> Yandex Disk
    items = sorted(
        grouped.items(),
        key=lambda kv: (-len(kv[1]), SUPPORTED_PLAYERS[kv[0][0]][1], kv[0][1].casefold()),
    )
    options = []
    for (pkey, fansub), ep_set in items:
        host_label = SUPPORTED_PLAYERS[pkey][0]
        label = f"{fansub} ({len(ep_set)} Bölüm)"
        options.append((host_label, label, f"{base_url}#{pkey}|{fansub}"))
    return options


def turkanime_episodes(anime, source):
    raw = source[2] if isinstance(source, (tuple, list)) and len(source) > 2 else anime.url
    base_url, _, frag = raw.partition("#")
    if "|" in frag:
        target_pkey, target_fansub = frag.split("|", 1)
    else:
        target_pkey, target_fansub = "", ""
    text = get(base_url).content.decode("utf-8", errors="replace")
    eps = _parse_episodes_js(text)
    seen_ep = {}
    for ep in eps:
        try:
            ep_no = int(ep.get("no"))
        except (TypeError, ValueError):
            continue
        if ep_no in seen_ep:
            continue
        for lk in ep.get("links") or []:
            if not isinstance(lk, dict):
                continue
            pkey = str(lk.get("player") or "").upper()
            fansub = clean(lk.get("fansub") or "Genel") or "Genel"
            if target_pkey and pkey != target_pkey:
                continue
            if target_fansub and fansub != target_fansub:
                continue
            direct = _extract_direct_url(pkey, lk.get("url"))
            if direct:
                safe_title = filename(anime.title)
                if len(safe_title.encode("utf-8")) > 180:
                    safe_title = safe_title.encode("utf-8")[:180].decode("utf-8", "ignore").strip()
                seen_ep[ep_no] = Video(
                    name=filename(f"{safe_title} - {ep_no:02d}.mp4"),
                    size=0,
                    url=direct,
                )
                break
    return sort_videos(list(seen_ep.values()))
