import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

import requests

SITE = "https://adonisfansub.com/"

YANDEX = "https://cloud-api.yandex.net/v1/disk/public/resources"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AnimeTerminal/1.4"
_HTTP_LOCAL = threading.local()


def session():
    """Return a thread-local requests.Session for safe concurrent access."""
    sess = getattr(_HTTP_LOCAL, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept-Encoding": "identity",
            }
        )
        _HTTP_LOCAL.session = sess
    return sess


def _platform_dirs():
    if os.name == "nt":
        local = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        roaming = Path(os.getenv("APPDATA") or Path.home() / "AppData" / "Roaming")
        return (
            local / "anime-terminal" / "cache",
            roaming / "anime-terminal",
            local / "anime-terminal" / "state",
        )
    return (
        Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "anime-terminal",
        Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
        / "anime-terminal",
        Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local" / "state")
        / "anime-terminal",
    )


CACHE_DIR, CONFIG_DIR, STATE_DIR = _platform_dirs()
INDEX_FILE = CACHE_DIR / "en-index-v1.json"
BOOKMARKS = CONFIG_DIR / "favorites.json"


def migrate_legacy_cache(legacy_dir=None, cache_dir=None, config_dir=None):
    """Safely migrate files from legacy cache directories without overwriting."""
    if legacy_dir is None:
        base = (
            Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
            if os.name == "nt"
            else Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache")
        )
        legacy_dir = base / "adonis-anime"
    cache_dir = cache_dir or CACHE_DIR
    config_dir = config_dir or CONFIG_DIR
    if not legacy_dir.is_dir():
        return []
    moved = []
    mappings = [("lang.txt", config_dir / "lang.txt")]
    for name in ("katalog", "depo", "english", "ia", "yandex"):
        mappings.append((f"{name}.json", cache_dir / f"diff-{name}.json"))
    for src_name, dst in mappings:
        src = legacy_dir / src_name
        if not src.is_file() or src.is_symlink() or dst.exists():
            continue
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            src.unlink()
            moved.append(dst)
        except OSError:
            continue
    return moved


EXT = {".mp4", ".mkv", ".avi", ".webm", ".m4v", ".mov", ".ts"}
ERRORS = (
    subprocess.SubprocessError,
    OSError,
    ValueError,
    KeyError,
    IndexError,
    TypeError,
    requests.RequestException,
)


@dataclass
class Anime:
    title: str
    alt: str
    terms: str
    count: str
    url: str
    score: str = ""
    kind: str = ""
    state: str = ""
    genres: str = ""
    cover: str = ""
    sub: str = "TR"


@dataclass
class Video:
    name: str
    size: int
    url: str
    checksum: str = ""
    section: str = ""


def clean(s):
    return "".join(c for c in str(s) if c.isprintable()).strip()


def norm(s):
    s = unicodedata.normalize("NFKD", s.lower().replace("ı", "i"))
    return "".join(c for c in s if c.isalnum())


def filename(s):
    name = re.sub(r'[<>:"/\\|?*]', "-", clean(s)).strip(" .")
    if not name:
        raise ValueError("Geçersiz dosya adı")
    if len(name.encode()) > 238:
        raise ValueError("Dosya adı çok uzun.")
    return name


def size(n):
    if not n:
        return "?"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if n < 1024:
            break
        n /= 1024
    return f"{n:.1f} {unit}"


LIMIT = threading.BoundedSemaphore(5)


def get(url, **kwargs):
    with LIMIT:
        r = session().get(url, timeout=(7, 35 if kwargs.get("stream") else 20), **kwargs)
    if not r.ok:
        r.close()
        raise ValueError(f"HTTP {r.status_code} · {urlparse(url).hostname}")
    return r


def label(el, css):
    found = el.select_one(css)
    return clean(found.get_text(" ", strip=True)) if found else ""


SITES = {
    "adonis": "Adonis Fansub",
    "depo": "Anime Deposu",
    "ia": "Internet Archive",
    "yandex": "Yandex Disk",
    "cinnet": "Cinnet Fansub",
    "turkanime": "TürkAnime Arşivi",
}


def total_size(videos):
    videos = list(videos)
    return (
        size(sum(v.size for v in videos))
        if all(v.size for v in videos)
        else "Boyut belirsiz"
    )


def sort_videos(videos):
    if not videos:
        raise ValueError("Klasörde erişilebilir video bulunamadı.")
    if len({(v.section, filename(v.name).casefold()) for v in videos}) != len(videos):
        raise ValueError(
            "Aynı adlı dosyalar var. Kaynak klasörü tarayıcıda kontrol et."
        )
    return sorted(
        videos,
        key=lambda v: [
            int(p) if p.isdigit() else p.casefold() for p in re.split(r"(\d+)", v.name)
        ],
    )


def selection(s, n):
    if norm(s) in ("hepsi", "tumu"):
        return list(range(n))
    chosen = set()
    for chunk in s.split(","):
        m = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", chunk)
        if not m:
            raise ValueError("Örnek seçim: 3 veya 1,4-6 veya hepsi")
        a, b = int(m[1]), int(m[2] or m[1])
        if not 1 <= a <= b <= n:
            raise ValueError(f"1 ile {n} arasında sıra numarası gir.")
        chosen.update(range(a - 1, b))
    return sorted(chosen)


REFRESH = 120


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, encoding="utf-8", delete=False
    ) as tmp:
        json.dump(data, tmp, ensure_ascii=False)
    os.replace(tmp.name, path)


def favorites():
    try:
        return {
            x
            for x in json.loads(BOOKMARKS.read_text(encoding="utf-8"))
            if isinstance(x, str)
        }
    except (OSError, ValueError, TypeError):
        return set()


def provider(a):
    if a.url.startswith("https://yadi.sk/"):
        return "yandex"
    if a.url.startswith(IA):
        return "ia"
    if a.url.startswith(MF):
        return "cinnet"
    if a.url.startswith(TURKANIME):
        return "turkanime"
    return "depo" if a.url.startswith(FOLDER) else "adonis"


def resolution(labels):
    values = set()
    for label in labels:
        text = label.lower()
        for n in re.findall(
            r"(?<!\d)(240|360|480|540|576|720|900|1080|1440|2160|4320)\s*[pi](?![a-z])",
            text,
        ):
            values.add(int(n))
        for n in re.findall(
            r"\d{3,4}\s*[x×]\s*(480|576|720|1080|1440|2160)(?!\d)", text
        ):
            values.add(int(n))
        if re.search(r"\b4k\b", text):
            values.add(2160)
    return " / ".join(f"{n}p" for n in sorted(values, reverse=True)) or "Belirsiz"


def cellwidth(s):
    return sum(
        2 if unicodedata.east_asian_width(ch) in "WF" else 1
        for ch in s
        if not unicodedata.combining(ch)
    )


def clip(text, width):
    if width < 1:
        return ""
    if cellwidth(text) <= width:
        return text
    text = text[: width - 1]
    while text and cellwidth(text) >= width:
        text = text[:-1]
    return text + "…"


def columns(left, right, width):
    left = clip(left, width - cellwidth(right) - 2)
    return left + " " * max(1, width - cellwidth(left) - cellwidth(right)) + right


@lru_cache(maxsize=16384)
def relevance(key, title, alt, terms):
    names = [norm(t) for t in (title, alt) if t]
    for index, name in enumerate(names):
        if name == key:
            return 1000 - index
    if any(n.startswith(key) for n in names):
        return 900 - min(80, len(names[0]) - len(key))
    if any(key in name for name in names):
        return 810
    if key in norm(terms):
        return 700
    if len(key) < 4 or len(key) > 90:
        return 0
    # Compare the typed prefix, not just the entire (often long) title.
    best = 0
    for name in names:
        if len(name) < len(key) * 0.65:
            continue
        for end in range(len(key) - 1, len(key) + 2):
            sample = name[:end]
            if not sample or not set(key[:2]).intersection(sample[:3]):
                continue
            score = SequenceMatcher(None, key, sample, autojunk=False).ratio()
            best = max(best, score)
    return int(best * 600) - min(len(title), 70) if best >= 0.78 else 0


def error(e):
    if isinstance(e, requests.RequestException):
        return "Bağlantı kurulamadı veya kesildi. Tekrar dene."
    return clean(e)[:260]


def default_dir():
    if shutil.which("xdg-user-dir"):
        p = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True)
        if p.returncode == 0 and p.stdout.strip():
            return Path(p.stdout.strip()) / "Anime"
    return Path.home() / "Downloads" / "Anime"


FOLDER = "https://drive.google.com/drive/folders/"

IA = "https://archive.org/details/"
MF = "https://www.mediafire.com/folder/"
TURKANIME = "https://raw.githubusercontent.com/Berke-aras/turkanime-arsiv/main/kaynak/b/"
