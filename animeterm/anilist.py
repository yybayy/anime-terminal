"""Optional disk-cached AniList metadata enrichment.

Strictly opt-in (controlled by config["anilist_enrich"]). Offline or failed
lookups are silently ignored and never block or slow down browsing.
"""

import json
import threading
import time

from .core import CACHE_DIR, ERRORS, norm, save_json, session

ANILIST_URL = "https://graphql.anilist.co"
CACHE_FILE = CACHE_DIR / "anilist-v1.json"
CACHE_TTL = 7 * 24 * 3600
MAX_ENTRIES = 500
MIN_INTERVAL = 1.2

QUERY = """
query ($search: String) {
  Media(search: $search, type: ANIME) {
    title { romaji english native }
    averageScore
    episodes
    genres
    status
    coverImage { medium }
  }
}
"""


def _load_cache(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


class AniList:
    def __init__(self, cache_path=None):
        self.cache_path = cache_path or CACHE_FILE
        self._lock = threading.Lock()
        self._cache = _load_cache(self.cache_path)
        self._inflight = set()
        self._last_req = 0.0
        self.changed = threading.Event()

    def get_cached(self, title):
        key = norm(title)
        if not key:
            return None
        with self._lock:
            entry = self._cache.get(key)
        if not isinstance(entry, dict):
            return None
        if time.time() - entry.get("ts", 0) > CACHE_TTL:
            return None
        return entry.get("data")

    def request(self, title, enabled=True):
        if not enabled or not title:
            return None
        cached = self.get_cached(title)
        if cached is not None:
            return cached
        key = norm(title)
        if not key:
            return None
        with self._lock:
            if key in self._inflight:
                return None
            self._inflight.add(key)
        threading.Thread(target=self._fetch, args=(key, title), daemon=True).start()
        return None

    def _fetch(self, key, title):
        data = None
        try:
            with self._lock:
                wait = MIN_INTERVAL - (time.monotonic() - self._last_req)
                if wait > 0:
                    time.sleep(wait)
                self._last_req = time.monotonic()
            resp = session().post(
                ANILIST_URL,
                json={"query": QUERY, "variables": {"search": title}},
                timeout=(5, 8),
            )
            if resp.ok:
                media = (resp.json() or {}).get("data", {}).get("Media")
                if isinstance(media, dict):
                    titles = media.get("title") or {}
                    data = {
                        "romaji": titles.get("romaji") or "",
                        "english": titles.get("english") or "",
                        "native": titles.get("native") or "",
                        "score": (
                            f"{media['averageScore'] / 10:.1f}"
                            if isinstance(media.get("averageScore"), (int, float))
                            else ""
                        ),
                        "episodes": media.get("episodes") or "",
                        "genres": [
                            str(g) for g in (media.get("genres") or [])[:5] if g
                        ],
                        "status": str(media.get("status") or ""),
                        "cover": ((media.get("coverImage") or {}).get("medium") or ""),
                    }
        except ERRORS:
            data = None
        finally:
            with self._lock:
                self._inflight.discard(key)
                if data is not None:
                    self._cache[key] = {"ts": time.time(), "data": data}
                    if len(self._cache) > MAX_ENTRIES:
                        oldest = sorted(
                            self._cache.items(), key=lambda kv: kv[1].get("ts", 0)
                        )[: len(self._cache) - MAX_ENTRIES]
                        for old_key, _ in oldest:
                            self._cache.pop(old_key, None)
                    try:
                        save_json(self.cache_path, self._cache)
                    except OSError:
                        pass
                    self.changed.set()
