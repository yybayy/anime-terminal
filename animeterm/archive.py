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


# Source language is independent of the UI language.
# (title, alternate search term, archive identifier, declared audio, scope)
EN_ITEMS = [
    (
        "One Piece 0001–1000 (HorribleSubs)",
        "One Piece",
        "one-piece-0001-1000-1999-horrible-subs",
        "?",
        "TV",
    ),
    (
        "Naruto Complete (001–220 + Movies) [BD 1080p HEVC Dual Audio]",
        "Naruto",
        "naruto-complete-001-220-bd-1080p-hevc-dual-audio",
        "Dual",
        "TV",
    ),
    (
        "Naruto Shippuden 152–175 [Taka 720p]",
        "Naruto Shippuuden",
        "taka-naruto-shippuuden-152-175-720p-8-e-2-b-92-bd",
        "?",
        "TV",
    ),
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
            sub="EN",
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


def index_rows(docs, english_query=False):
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
        description = clean(item.get("description") or "")[:1600]
        if re.search(r"(?i)\b(?:horrible\s*subs|subsplease)\b", title):
            info += " fansub English sub"
        if re.search(
            r"(?i)\b(?:naruto|one piece|boruto|dragon ball|bleach|detective conan|attack on titan|demon slayer|hunter x hunter|jujutsu kaisen|my hero academia|fairy tail|one punch man|black clover|shingeki no kyojin)\b",
            title,
        ):
            info += " anime"
        if (english_query or EN_LABEL.search(description)) and not re.search(
            r"(?i)(no|without) english sub", description
        ):
            info += " English sub"
        if re.search(
            r"(?i)\b(?:game|dub only|recap|parody|clip|teaser|highlights|behind the scenes|tiktok|cosplay|commercial|fan made|gacha|unboxing)\b",
            info,
        ):
            continue
        if re.search(r"(?i)naruto hicho|hungry days|anim[e] newsnetwork", title):
            continue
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
            sub="EN",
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
        docs = get(
            "https://archive.org/advancedsearch.php",
            headers={"Accept-Encoding": "gzip"},
            params=params,
        ).json()["response"]["docs"]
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
        data = get(
            "https://archive.org/metadata/" + key, headers={"Accept-Encoding": "gzip"}
        ).json()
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
            local = stem + Path(name).suffix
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
                    filename(local),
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


# Additional public records where captions are declared in the description
# or by a named English subtitle group. Do not cache full descriptions.
MORE_QUERY = 'mediatype:movies AND NOT access-restricted-item:true AND NOT identifier:youtube-* AND NOT (subject:hentai OR subject:nsfw OR subject:adult OR subject:porn OR title:hentai) AND (title:subsplease OR title:horriblesubs OR title:"horrible subs" OR ((subject:anime OR subject:fansub OR title:anime OR title:naruto OR title:"one piece" OR title:boruto OR title:"dragon ball" OR title:bleach OR title:"detective conan" OR title:"attack on titan" OR title:"demon slayer" OR title:"hunter x hunter" OR title:"jujutsu kaisen" OR title:"my hero academia" OR title:"fairy tail" OR title:"one punch man" OR title:"black clover" OR title:"shingeki no kyojin") AND (description:"english sub" OR description:"english subs" OR description:"english subtitles" OR description:"eng sub" OR title:"english sub" OR title:"eng sub" OR title:"english subbed" OR title:"eng subs" OR title:"english subs")))'

TR_IA_QUERY = 'mediatype:movies AND NOT access-restricted-item:true AND NOT identifier:youtube-* AND NOT (subject:hentai OR subject:nsfw OR subject:adult OR subject:porn) AND (subject:anime OR subject:"Japanese Animation" OR title:anime OR title:fansub OR title:naruto OR title:"one piece" OR title:digimon OR title:pokemon OR title:hellsing OR title:basilisk OR title:bleach OR title:"death note") AND (title:"türkçe" OR title:"turkce" OR title:"tr altyazi" OR title:"tr altyazı" OR title:"turkish sub" OR title:"turkish dub" OR title:"türkçe dublaj" OR title:"turkce dublaj" OR title:vosttr OR subject:"turkish" OR subject:"türkçe" OR description:"türkçe altyazı" OR description:"turkce altyazi" OR description:"türkçe dublaj" OR description:"turkce dublaj")'

DUB_QUERY = 'mediatype:movies AND NOT access-restricted-item:true AND NOT identifier:youtube-* AND NOT (subject:hentai OR subject:nsfw OR subject:adult OR subject:porn OR title:hentai OR title:review OR title:reaction OR title:trailer) AND (subject:anime OR subject:"Japanese Animation" OR collection:(anime OR anime-series OR animepacks OR anime_miscellaneous)) AND (title:"english dub" OR title:"eng dub" OR title:"dubbed" OR title:"dual audio" OR title:"dual-audio" OR subject:"english dub" OR subject:"dual audio" OR description:"english dub" OR description:"dual audio" OR description:"eng dub")'

COLLECTION_QUERY = 'collection:(anime OR anime-series OR animepacks) AND mediatype:movies AND NOT access-restricted-item:true AND NOT identifier:youtube-* AND NOT (subject:hentai OR subject:nsfw OR subject:adult OR subject:porn OR title:hentai OR title:review OR title:reaction OR title:trailer) AND (title:1080p OR title:2160p OR title:4k OR title:720p OR title:bdrip OR title:bluray OR title:x265 OR title:hevc OR title:subbed OR title:subsplease OR title:horriblesubs)'

FOREIGN_NON_EN = re.compile(
    r"\b(?:sub espa[nñ]ol|espa[nñ]ol|sub indo|indo sub|vostfr|sub ita|sub pt|pt-br|legende|hindi|tamil|telugu|arabic|german sub|sub deutsch|korean dub|russian dub)\b",
    re.I,
)
DUAL_RE = re.compile(r"\b(?:dual[ ._-]?audio|eng(?:lish)?\s*\+\s*jap(?:anese)?|multi[ ._-]?audio)\b", re.I)
EN_DUB_RE = re.compile(r"\b(?:eng(?:lish)?[ ._-]*dub(?:bed)?|dubbed)\b", re.I)
TR_DUB_RE = re.compile(r"\b(?:t[uü]rk[cç]e[ ._-]*dublaj|turkish[ ._-]*dub)\b", re.I)
TR_SUB_RE = re.compile(r"\b(?:t[uü]rk[cç]e|turkce|tr[ ._-]*altyaz[iı]|turkish[ ._-]*sub|vosttr)\b", re.I)


def _audio_codec(title):
    audio = re.findall(
        r"(?<![a-z0-9])(?:FLAC|AAC|E-?AC-?3|AC-?3|OPUS|DTS-HD|DTS|TrueHD)(?![a-z0-9])",
        title,
        re.I,
    )
    return "+".join(dict.fromkeys(c.upper() for c in audio)) or "?"


def _kind_from(info, title, default="TV"):
    if re.search(r"\bova\b", info, re.I):
        return "OVA"
    if re.search(r"\b(movie|film)\b", title, re.I):
        return "Film"
    return default


def _parse_generic_docs(docs, force_sub=None):
    rows = {}
    for item in docs:
        if not isinstance(item, dict):
            continue
        ident = item.get("identifier", "")
        if not isinstance(ident, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._-]{1,150}", ident
        ):
            continue
        if not isinstance(item.get("format"), list) or not MEDIA.intersection(
            item["format"]
        ):
            continue
        title = clean(item.get("title") or "")[:220]
        if not title:
            continue
        subjects = item.get("subject") or []
        tags = (
            " ".join(map(str, subjects))
            if isinstance(subjects, list)
            else str(subjects)
        )[:1000]
        info = f"{title} {tags}"
        if SKIP.search(info) or re.search(r"(?i)\b(?:recap|parody|clip|teaser|cosplay|tiktok|unboxing)\b", info):
            continue
        if force_sub == "EN" and FOREIGN_NON_EN.search(info) and not EN_LABEL.search(info):
            continue
        if force_sub == "TR":
            sub = "TR DUB" if TR_DUB_RE.search(info) else "TR"
            state = "TR Dublaj" if sub == "TR DUB" else "TR altyazı"
        elif force_sub == "DUB":
            sub = "DUAL" if DUAL_RE.search(info) else "EN DUB"
            state = "Dual Audio" if sub == "DUAL" else "EN Dub"
        else:
            if TR_DUB_RE.search(info):
                sub, state = "TR DUB", "TR Dublaj"
            elif TR_SUB_RE.search(info):
                sub, state = "TR", "TR altyazı"
            elif DUAL_RE.search(info):
                sub, state = "DUAL", "Dual Audio"
            elif EN_DUB_RE.search(info):
                sub, state = "EN DUB", "EN Dub"
            else:
                sub, state = "EN", "EN · IA"
        codec = _audio_codec(title)
        kind = _kind_from(info, title, sub if sub in ("EN", "DUAL") else "TV")
        rows[IA + ident] = Anime(
            title,
            "",
            tags[:300],
            kind,
            IA + ident,
            kind=kind,
            state=state,
            sub=sub,
            genres="Audio · " + codec,
        )
    return list(rows.values())


def dub_rows(docs):
    return _parse_generic_docs(docs, force_sub="DUB")


def _cached_ia_index(cache_name, query, rows_limit, parser):
    from dataclasses import asdict

    path = INDEX_FILE.with_name(cache_name)
    old = []
    try:
        old = [Anime(**d) for d in json.loads(path.read_text(encoding="utf8"))]
        if old and time.time() - path.stat().st_mtime < INDEX_TTL:
            return old, ""
    except (OSError, TypeError, ValueError):
        old = []
    try:
        data = get(
            "https://archive.org/advancedsearch.php",
            headers={"Accept-Encoding": "gzip"},
            params={
                "q": query,
                "fl[]": ["identifier", "title", "subject", "format"],
                "rows": rows_limit,
                "output": "json",
                "sort[]": "downloads desc",
            },
        ).json()["response"]
        rows = parser(data.get("docs") or [])
        if not rows:
            raise ValueError("Empty")
    except ERRORS:
        return old, f"{cache_name} çevrimdışı" if not old else ""
    try:
        save_json(path, [asdict(a) for a in rows])
    except OSError:
        pass
    return rows, ""


def tr_archive_index(force=False):
    if force:
        INDEX_FILE.with_name("tr-ia-v1.json").unlink(missing_ok=True)
    return _cached_ia_index(
        "tr-ia-v1.json",
        TR_IA_QUERY,
        500,
        lambda docs: _parse_generic_docs(docs, force_sub="TR"),
    )


def dub_index(force=False):
    if force:
        INDEX_FILE.with_name("en-dub-v1.json").unlink(missing_ok=True)
    return _cached_ia_index("en-dub-v1.json", DUB_QUERY, 3000, dub_rows)


def collection_index(force=False):
    if force:
        INDEX_FILE.with_name("en-col-v1.json").unlink(missing_ok=True)
    return _cached_ia_index(
        "en-col-v1.json",
        COLLECTION_QUERY,
        3500,
        lambda docs: _parse_generic_docs(docs, force_sub="EN"),
    )


def live_archive_search(query, limit=60):
    """Run an on-demand live Archive.org search for any anime title."""
    cleaned = re.sub(r'["\\():]+', " ", str(query or "")).strip()
    if len(cleaned) < 2:
        return []
    q = (
        f'mediatype:movies AND NOT access-restricted-item:true '
        f'AND NOT identifier:youtube-* '
        f'AND NOT (subject:hentai OR subject:nsfw OR subject:adult OR subject:porn) '
        f'AND (collection:anime OR collection:anime_miscellaneous OR collection:animepacks '
        f'OR subject:anime OR subject:"Japanese Animation" OR title:anime OR title:fansub) '
        f'AND title:("{cleaned}")'
    )
    data = get(
        "https://archive.org/advancedsearch.php",
        headers={"Accept-Encoding": "gzip"},
        params={
            "q": q,
            "fl[]": ["identifier", "title", "subject", "format"],
            "rows": limit,
            "output": "json",
            "sort[]": "downloads desc",
        },
    ).json()["response"]
    return _parse_generic_docs(data.get("docs") or [], force_sub=None)


def expanded_index(force=False):
    import queue
    import threading
    from dataclasses import asdict

    path = INDEX_FILE.with_name("supplement-v1.json")

    def load_supplement():
        old = []
        try:
            old = [Anime(**d) for d in json.loads(path.read_text(encoding="utf8"))]
            if not force and old and time.time() - path.stat().st_mtime < INDEX_TTL:
                return old, ""
        except (OSError, TypeError, ValueError):
            pass
        try:
            data = get(
                "https://archive.org/advancedsearch.php",
                headers={"Accept-Encoding": "gzip"},
                params={
                    "q": MORE_QUERY,
                    "fl[]": ["identifier", "title", "subject", "format"],
                    "rows": 3500,
                    "output": "json",
                    "sort[]": "downloads desc",
                },
            ).json()["response"]
            docs = data["docs"]
            rows = index_rows(docs, english_query=True)[len(EN_ITEMS) :]
            if not rows:
                raise ValueError("Empty")
        except ERRORS:
            return old, "EN ek dizin çevrimdışı"
        try:
            save_json(path, [asdict(a) for a in rows])
        except OSError:
            pass
        return rows, ""

    replies = queue.Queue()

    def run(idx, fn):
        try:
            replies.put((idx, fn()))
        except Exception:
            replies.put((idx, ([], "")))

    tasks = [
        load_supplement,
        lambda: dub_index(force),
        lambda: collection_index(force),
    ]
    for i, fn in enumerate(tasks):
        threading.Thread(target=run, args=(i, fn), daemon=True).start()
    merged = {}
    warnings = []
    for _ in tasks:
        _, (items, warn) = replies.get()
        if warn:
            warnings.append(warn)
        for item in items:
            merged.setdefault(item.url, item)
    return list(merged.values()), " · ".join(warnings)
