import hashlib
import json
import re
import time
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from .core import (
    ERRORS,
    EXT,
    IA,
    INDEX_FILE,
    MF,
    Anime,
    Video,
    clean,
    filename,
    get,
    provider,
    resolution,
    save_json,
    sort_videos,
)

# Curated public metadata records. Languages are publisher labels, not a
# guarantee that the selected TV can display a particular subtitle track.

EXTRA = {
    "ia": [
        (
            "Yofukashi no Uta",
            "Call of the Night",
            "yofukashi-no-uta-s-2-b-1",
            "TR altyazı",
            "S1–S2",
        ),
        (
            "Touhou Gensou Mangekyou",
            "Memories of Phantasm",
            "touhou-gensou-mangekyou-complete-series-4k-tr",
            "TR · upscale",
            "OVA",
        ),
        ("Death Note", "", "death-note-s-1-b-1", "TR altyazı", "TV"),
        ("Nineteen 19", "", "4064037", "TR altyazı", "OVA"),
        (
            "Aggretsuko Season 5",
            "Aggressive Retsuko",
            "aggretsukoseason5",
            "TR altyazı",
            "Kısmi",
        ),
        ("Angel Beats!", "", "angelbeats-01-tr-animewho", "Altyazı belirsiz", "Kısmi"),
        ("Steins;Gate", "", "judas-steins-gate-s-01-e-01", "Altyazı belirsiz", "Kısmi"),
    ],
    "cinnet": [
        ("Black Lagoon", "", "s9320qese2jes", "VOSTTR etiketi", "TV"),
    ],
}


# EN is a separate collection, independent of the UI language.
# (title, alternate search term, archive identifier, declared audio, scope)
EN_ITEMS = [
    ("Your Name", "Kimi no Na wa", "your-name-2016-2160p", "?", "Film"),
    ("Lucky Star", "Virus123", "virus123-lucky-star-english-sub-1080p", "?", "TV"),
    (
        "Fight! Iczer-One",
        "Iczer 1",
        "Fight-Iczer-One-1985-1080p-x265-English-Sub",
        "?",
        "OVA",
    ),
    ("Macross", "Super Dimension Fortress", "Macross-1080p", "AC-3 + AAC", "EP 02"),
    (
        "Fresh Precure!",
        "Precure",
        "fresh-precure08v2bdrip1080ph264_flac-english-sub",
        "FLAC",
        "EP 08",
    ),
    (
        "Uruwashi no Yoi no Tsuki",
        "In the Clear Moonlit Dusk",
        "uruwashi-no-yoi-no-tsuki-1080p-subsplease-batch",
        "?",
        "TV",
    ),
]


def english_catalog():
    return [
        Anime(
            title,
            alt,
            "EN " + audio + " " + kind,
            kind,
            IA + key,
            kind=kind,
            state="EN subs",
            genres="Audio · " + audio,
        )
        for title, alt, key, audio, kind in EN_ITEMS
    ]


INDEX_TTL = 6 * 3600
INDEX_QUERY = 'mediatype:movies AND (subject:anime OR subject:fansub OR subject:"Japanese Animation" OR title:subsplease OR title:anime OR subject:animes OR subject:"anime series" OR subject:"anime movie" OR subject:"japanese anime" OR title:fanSub) AND (title:"English Subtitles" OR title:"English sub" OR title:"Eng sub" OR title:"Eng subs" OR title:"English subbed" OR title:engsub OR title:"english subs" OR title:"eng subbed" OR subject:"english subs" OR subject:"eng subs" OR subject:engsub OR subject:"english subbed" OR subject:"english hardsubs" OR title:"english hardsubs" OR subject:"English subtitles" OR subject:"English sub" OR subject:"eng sub" OR description:"English subtitles" OR description:"English subbed" OR description:"English subs" OR description:"eng sub" OR description:"subtitles English" OR description:"English subtitle" OR description:"English hardsubs") AND NOT access-restricted-item:true AND NOT identifier:youtube-* AND NOT (subject:hentai OR subject:nsfw OR subject:adult OR subject:erotica OR subject:tokusatsu OR subject:porn OR title:hentai OR title:nsfw OR title:trailer OR title:review OR title:live-action)'
EN_LABEL = re.compile(r"\beng(?:lish)?[ ._-]*(?:sub|hard|soft)", re.I)
SKIP = re.compile(
    r"\b(?:hentai|nsfw|xxx|porn\w*|adult|explicit|erotic\w*|lolicon|shotacon|uncensored|ecchi|18\+|live.action|trailer|reaction|review|interview|commercial|making of|opening|ending|amv|soundtrack|music video|gameplay|walkthrough|tutorial|promo|karaoke|ost|concert|tokusatsu|compilation of clips|cream lemon|shoujo tsubaki|night shift nurses)\b",
    re.I,
)
MEDIA = {"MPEG4", "Matroska", "Cinepack", "h.264", "QuickTime", "WebM"}


def index_rows(docs):
    rows = {a.url: a for a in english_catalog()}
    for item in docs:
        if not isinstance(item, dict):
            continue
        ident = item.get("identifier", "")
        if not isinstance(ident, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._-]{1,150}", ident
        ):
            continue
        if (
            IA + ident in rows
            or not isinstance(item.get("format"), list)
            or not MEDIA.intersection(item["format"])
        ):
            continue
        title = clean(item.get("title") or "")[:220]
        subjects = item.get("subject") or []
        tags = (
            " ".join(map(str, subjects))
            if isinstance(subjects, list)
            else str(subjects)
        )[:1000]
        info = title + " " + tags
        if not title or SKIP.search(info) or not EN_LABEL.search(info):
            continue
        if not re.search(
            r"\b(animes?|fansub|subsplease|japanese animation)\b", info, re.I
        ):
            continue
        if re.search(r"\b(?:no|without) english sub", info, re.I):
            continue
        title = (
            re.sub(
                r"^\s*\[?eng(?:lish)?[ ._-]*sub(?:bed|titles|s)?\]?\s*[-:]*\s*",
                "",
                title,
                flags=re.I,
            )
            or title
        )
        audio = re.findall(
            r"(?<![a-z0-9])(?:FLAC|AAC|E-?AC-?3|AC-?3|OPUS|DTS-HD|DTS|TrueHD)(?![a-z0-9])",
            title,
            re.I,
        )
        codec = "+".join(dict.fromkeys(c.upper() for c in audio)) or "?"
        kind = (
            "OVA"
            if re.search(r"\bova\b", info, re.I)
            else "Film"
            if re.search(r"\b(movie|film)\b", title, re.I)
            else "EN"
        )
        rows[IA + ident] = Anime(
            title,
            "",
            tags[:300],
            kind,
            IA + ident,
            kind=kind,
            state="EN · etiket",
            genres="Audio · " + codec,
        )
    return list(rows.values())


def english_index(force=False):
    old = []
    try:
        old = index_rows(json.loads(INDEX_FILE.read_text(encoding="utf-8")))
        if (
            not force
            and len(old) > len(EN_ITEMS)
            and time.time() - INDEX_FILE.stat().st_mtime < INDEX_TTL
        ):
            return old, ""
    except (OSError, ValueError, TypeError, AttributeError):
        old = []
    try:
        params = {
            "q": INDEX_QUERY,
            "fl[]": ["identifier", "title", "subject", "format"],
            "rows": 5000,
            "output": "json",
            "sort[]": "downloads desc",
        }
        docs = get("https://archive.org/advancedsearch.php", params=params).json()[
            "response"
        ]["docs"]
        rows = index_rows(docs)
        if len(rows) <= len(EN_ITEMS):
            raise ValueError("Empty index")
    except ERRORS:
        return (old or english_catalog()), (
            "Çevrimdışı · önbellek" if old else "Arşive erişilemedi · başlangıç listesi"
        )
    try:
        save_json(INDEX_FILE, docs)
    except OSError:
        return rows, "Önbellek yazılamadı"
    return rows, ""


def video_tag(a):
    known = {"your-name-2016-2160p": "2160p", "Macross-1080p": "1080p"}
    if a.url.startswith(IA):
        token = a.url.rsplit("/", 1)[-1]
        if token in known:
            return known[token]
        return tag_text(a.title + " " + token)
    return tag_text(a.title)


@lru_cache(maxsize=5000)
def tag_text(title):
    label = resolution([title])
    return "" if label == "Belirsiz" else label


def extra_rows():
    return [
        Anime(
            title,
            alt,
            "",
            kind,
            (IA if site == "ia" else MF) + key,
            kind=kind,
            state=language,
            genres=language,
        )
        for site, items in EXTRA.items()
        for title, alt, key, language, kind in items
    ]


def extra_videos(anime):
    key = anime.url.rsplit("/", 1)[-1]
    videos = []
    if provider(anime) == "ia":
        data = get("https://archive.org/metadata/" + key).json()
        if (
            data.get("is_dark")
            or str(data.get("metadata", {}).get("access-restricted-item")).lower()
            == "true"
        ):
            raise ValueError("Arşiv erişime açık değil.")
        for item in data.get("files", []):
            name = item["name"]
            if (
                item.get("private")
                or item.get("source") != "original"
                or Path(name).suffix.lower() not in EXT
            ):
                continue
            height = str(item.get("height", ""))
            stem = Path(name).stem
            if height.isdecimal() and resolution([stem]) != height + "p":
                stem += " [" + height + "p]"
            url = "https://archive.org/download/" + key + "/" + quote(name, safe="/")
            local = filename(stem + Path(name).suffix)
            if len(local.encode("utf-8")) > 220:
                token = hashlib.sha256(name.encode()).hexdigest()[:10]
                local = (
                    stem.encode()[:170].decode("utf-8", "ignore")
                    + "-"
                    + token
                    + Path(name).suffix
                )
            videos.append(
                Video(
                    local,
                    int(item.get("size") or 0),
                    url,
                    section=str(Path(name).parent) if "/" in name else "",
                )
            )
    else:
        data = get(
            "https://www.mediafire.com/api/1.5/folder/get_content.php",
            params={
                "folder_key": key,
                "content_type": "files",
                "response_format": "json",
            },
        ).json()
        for item in data["response"]["folder_content"]["files"]:
            name = item["filename"]
            url = item["links"]["normal_download"]
            if Path(name).suffix.lower() in EXT and url.startswith(
                "https://www.mediafire.com/file/"
            ):
                videos.append(
                    Video(filename(name), int(item["size"]), url, item.get("hash", ""))
                )
    return sort_videos(videos)


def extra_quality(videos):
    return resolution(v.name for v in videos)
