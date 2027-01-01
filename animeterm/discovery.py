"""Conservative grouping, media filename hints, and half-block cover previews."""

import io
import re
import threading
import time
from functools import lru_cache

from .core import get, provider

COVER_HOSTS = (
    "https://i0.wp.com/adonisfansub.com/",
    "https://adonisfansub.com/wp-content/",
    "https://s4.anilist.co/",
)


@lru_cache(maxsize=4096)
def series(title):
    # Keep years, remakes and film suffixes. Only explicit episode markers
    # or a season followed by an episode are safe to strip.
    title = re.sub(r"^\[(?:English Sub|Eng Sub|SubsPlease)\]\s*", "", title, flags=re.I)
    parts = re.split(
        r"(?i)(?:^|[\s\-#_])(?:s\d{1,2}\s*e|ep(?:isode)?\.?\s*|e(?=\d{2,3}\b)|season\s+\d+\s+episode\s*)\d{1,4}\b",
        title,
        maxsplit=1,
    )
    base = re.sub(
        r"(?i)\s*[\[(]?(?:english sub(?:titles|bed)?|eng subs?)[\])]?$", "", parts[0]
    ).strip(" -_")
    base = re.sub(r"(?i)\s+season\s+\d+$", "", base).strip()
    return base if len(base) >= 4 else title


def groups(rows):
    result = {}
    for a in rows:
        key = re.sub(r"[ ._\-]+", " ", series(a.title).casefold()).strip()
        result.setdefault((a.sub, provider(a), key), []).append(a)
    return result


def hints(name):
    audio = re.findall(r"(?i)\b(?:FLAC|AAC|DTS(?:-HD)?|TrueHD|E-?AC-?3|Opus)\b", name)
    channels = re.search(r"\b[1257]\.[01]\b", name)
    hdr = re.search(r"(?i)\b(HDR10\+?|HDR|Dolby Vision|HLG)\b", name)
    return (
        " · ".join(
            dict.fromkeys(
                [a.upper() for a in audio] + [x[0] for x in (channels, hdr) if x]
            )
        )
        or "?"
    )


def rgb_to_xterm256(r, g, b):
    """Map an RGB triplet to the nearest xterm 256-color palette index."""
    return 16 + sum(round(c / 51) * w for c, w in zip((r, g, b), (36, 6, 1)))


def image_to_halfblocks(im, width=24, height=16):
    """Convert a PIL image to rows of (top_color, bottom_color) tuples.

    Each terminal row renders 2 vertical pixels using Unicode upper half block ``▀``.
    """
    if height % 2:
        height += 1
    rgb = im.convert("RGB").resize((width, height))
    rows = []
    for y in range(0, height, 2):
        row = []
        for x in range(width):
            top = rgb_to_xterm256(*rgb.getpixel((x, y)))
            bot = rgb_to_xterm256(*rgb.getpixel((x, y + 1)))
            row.append((top, bot))
        rows.append(row)
    return rows


class Covers:
    """Load one small source thumbnail at a time, on demand."""

    def __init__(self):
        self.cache = {}
        self.busy = False
        self.changed = threading.Event()
        self.key = None
        self.when = 0

    def preview(self, a):
        if not a or not a.cover:
            return None
        url = a.cover
        if url != self.key:
            self.key = url
            self.when = time.monotonic() + 0.45
        if url not in self.cache and not self.busy and time.monotonic() > self.when:
            self.busy = True
            threading.Thread(target=self._read, args=(url,), daemon=True).start()
        return self.cache.get(url)

    def _read(self, url):
        pixels = None
        try:
            from PIL import Image

            if not url.startswith(COVER_HOSTS):
                return
            with get(url, stream=True) as response:
                data = response.raw.read(900001)
                if len(data) > 900000:
                    return
            with Image.open(io.BytesIO(data)) as im:
                if im.width * im.height > 4000000:
                    return
                pixels = image_to_halfblocks(im, width=24, height=16)
        except Exception:
            pass
        finally:
            if len(self.cache) > 80:
                self.cache.clear()
            self.cache[url] = pixels
            self.changed.set()
            self.busy = False
