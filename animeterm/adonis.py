import re
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from .core import EXT, SITE, YANDEX, Anime, Video, clean, get, label, sort_videos
from .drive import drive_data


def catalog():
    html = BeautifulSoup(get(SITE + "a-z-liste/").content, "html.parser")
    rows = []
    for a in html.select("a.am-az__link[href]"):
        url = urljoin(SITE, a["href"])
        title = label(a, ".am-az__title")
        if url.startswith(SITE) and title:
            rows.append(
                Anime(
                    title,
                    label(a, ".am-az__alt"),
                    a.parent.get("data-search", ""),
                    label(a, ".am-az__latest"),
                    url,
                    label(a, ".am-score-inline"),
                    label(a, ".am-type-badge"),
                    label(a, ".am-status-indicator"),
                    label(a, ".am-az__genres"),
                    (a.select_one("img") or {}).get("src", ""),
                )
            )
    if not rows:
        raise ValueError("Katalog okunamadı. Site yapısı değişmiş olabilir.")
    return rows


def sources(anime):
    html = BeautifulSoup(get(anime.url).content, "html.parser")
    result = []
    for row in html.select(".am-dl-row"):
        for a in row.select("a.am-host[href]"):
            link = a["href"]
            host = urlparse(link).hostname
            if host == "drive.google.com":
                kind = "Google Drive"
            elif host in (
                "yadi.sk",
                "disk.yandex.com.tr",
                "disk.yandex.ru",
                "disk.yandex.com",
            ):
                kind = "Yandex Disk"
            else:
                continue
            result.append((kind, label(row, ".am-dl-row__quality"), link))
    if not result:
        raise ValueError("Desteklenen bir klasör bulunamadı.")
    return result


def drive(link, seen=None, section=""):
    seen = set() if seen is None else seen
    parts = urlparse(link)
    folder = re.search(r"/folders/([\w-]+)", parts.path)
    ident = folder[1] if folder else parse_qs(parts.query).get("id", [""])[0]
    if not re.fullmatch(r"[\w-]+", ident):
        raise ValueError("Bu bağlantı herkese açık bir Drive klasörü değil.")
    if ident in seen:
        return []
    if len(seen) >= 30:
        raise ValueError("Çok fazla alt klasör var.")
    seen.add(ident)
    data = drive_data(ident, parts.query)
    if data[1]:
        raise ValueError(
            "Drive listeyi kısalttı. Tam liste için klasörü tarayıcıda aç."
        )
    videos = []
    for x in data[0] or []:
        fid, name, mime = x[0], clean(x[2]), x[3]
        if not re.fullmatch(r"[\w-]+", fid):
            continue
        if mime == "application/vnd.google-apps.folder":
            videos.extend(
                drive(
                    "https://drive.google.com/drive/folders/" + fid,
                    seen,
                    section + "/" + name,
                )
            )
        elif Path(name).suffix.lower() in EXT:
            videos.append(
                Video(
                    name,
                    int(x[13] or 0),
                    "https://drive.google.com/uc?export=download&id=" + fid,
                    section=section,
                )
            )
    return videos


def yandex(link, path="/", depth=0):
    if depth > 5:
        raise ValueError("Çok fazla iç içe klasör var.")
    videos = []
    offset = 0
    while True:
        params = {"public_key": link, "limit": 100}
        if path != "/":
            params["path"] = path
        if offset:
            params["offset"] = offset
        data = get(YANDEX, params=params).json()
        sub = data.get("_embedded", {})
        items = sub["items"] if sub else [data]
        for x in items:
            if x["type"] == "dir":
                videos.extend(yandex(link, x["path"], depth + 1))
            elif Path(x["name"]).suffix.lower() in EXT:
                videos.append(
                    Video(
                        clean(x["name"]),
                        int(x["size"]),
                        x["file"],
                        x.get("sha256", ""),
                        path.strip("/"),
                    )
                )
        offset += len(items)
        if offset >= sub.get("total", 0) or not items:
            return videos


def episodes(src):
    kind, _, link = src
    videos = drive(link) if kind == "Google Drive" else yandex(link)
    return sort_videos(videos)
