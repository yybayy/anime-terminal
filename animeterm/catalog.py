import json
import queue
import tempfile
import threading
import time
from dataclasses import asdict

from .adonis import catalog, episodes, sources
from .archive import (
    EXTRA,
    english_index,
    expanded_index,
    extra_quality,
    extra_rows,
    extra_videos,
    tr_archive_index,
)
from .core import CACHE_DIR, SITES, Anime, error, norm, provider, resolution, save_json
from .depot import depo_catalog, depo_content, depo_view, yandex_rows
from .turkanime import turkanime_catalog, turkanime_episodes, turkanime_sources


def catalog_changes(rows, site="adonis"):
    """Compare public counts with the last successful run, without logging searches."""
    base = CACHE_DIR
    name = "katalog" if site == "adonis" else site
    cache = base / f"diff-{name}.json"
    try:
        previous = json.loads(cache.read_text(encoding="utf-8"))
        if not isinstance(previous, dict):
            previous = {}
    except (OSError, ValueError):
        previous = {}
    current = {a.url: a.count for a in rows}
    if current != previous:
        try:
            base.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=base, mode="w", delete=False) as f:
                json.dump(current, f)
            import os

            os.replace(f.name, cache)
        except OSError:
            pass
    return {url for url in current if previous and previous.get(url) != current[url]}


def both_catalogs(force=False):
    replies = queue.Queue()

    def read(site, loader):
        try:
            path = CACHE_DIR / (site + ".json")
            if not force and path.exists() and time.time() - path.stat().st_mtime < 115:
                try:
                    rows = [
                        Anime(**a) for a in json.loads(path.read_text(encoding="utf8"))
                    ]
                    if rows:
                        replies.put((site, rows))
                        return
                except (ValueError, TypeError, OSError):
                    pass
            rows = loader()
            if rows:
                try:
                    save_json(path, [asdict(a) for a in rows])
                except OSError:
                    pass
            replies.put((site, rows))
        except Exception:
            replies.put((site, []))

    extra_q = queue.Queue()

    def load_extra(name, fn):
        try:
            extra_q.put((name, fn()))
        except Exception:
            extra_q.put((name, ([], "")))

    for name, fn in (
        ("turkanime", lambda: turkanime_catalog(force)),
        ("tr_ia", lambda: tr_archive_index(force)),
    ):
        threading.Thread(target=load_extra, args=(name, fn), daemon=True).start()

    for site, loader in (("adonis", catalog), ("depo", depo_catalog)):
        threading.Thread(target=read, args=(site, loader), daemon=True).start()
    loaded = {}
    deadline = time.monotonic() + 16
    for _ in range(2):
        try:
            name, items = replies.get(timeout=max(0, deadline - time.monotonic()))
            loaded[name] = items
        except queue.Empty:
            break
    missing = [SITES[k] for k in ("adonis", "depo") if not loaded.get(k)]
    for site in ("adonis", "depo"):
        if not loaded.get(site):
            try:
                loaded[site] = [
                    Anime(**a)
                    for a in json.loads(
                        (CACHE_DIR / (site + ".json")).read_text(encoding="utf8")
                    )
                ]
            except (ValueError, TypeError, OSError):
                pass
    extra_deadline = time.monotonic() + 10
    extra_loaded = {}
    for _ in range(2):
        try:
            name, (items, _) = extra_q.get(
                timeout=max(0, extra_deadline - time.monotonic())
            )
            extra_loaded[name] = items
        except queue.Empty:
            break
    rows = loaded.get("adonis", []) + loaded.get("depo", [])
    # Share aliases between matching titles so English searches find both.
    aliases = {norm(a.title): (a.alt, a.terms) for a in loaded.get("adonis", [])}
    rows.extend(extra_rows())
    rows.extend(yandex_rows())
    rows.extend(extra_loaded.get("tr_ia", []))
    rows.extend(extra_loaded.get("turkanime", []))
    for a in rows:
        if norm(a.title) in aliases:
            alt, terms = aliases[norm(a.title)]
            a.alt, a.terms = a.alt or alt, terms
    return sorted(rows, key=lambda a: norm(a.title)), (
        " · ".join(missing) + " açılamadı · F5" if missing else ""
    )


def unified_catalog(force=False, english=False, partial=None):
    loaders = [english_index, expanded_index]
    if not english:
        loaders.insert(0, both_catalogs)
    replies = queue.Queue()

    def load(index, func):
        try:
            result = func(force)
        except Exception as exc:
            result = [], error(exc)
        replies.put((index, result))

    for i, func in enumerate(loaders):
        threading.Thread(target=load, args=(i, func), daemon=True).start()
    results = {}
    for _ in loaders:
        i, results_for_source = replies.get()
        results[i] = results_for_source
        rows = {}
        warnings = []
        for n in sorted(results):
            items, msg = results[n]
            if msg:
                warnings.append(msg)
            for item in items:
                rows.setdefault(item.url, item)
        merged = sorted(rows.values(), key=lambda a: (norm(a.title), a.sub != "TR"))
        if partial and merged and len(results) < len(loaders):
            partial(merged)
    return merged, " · ".join(warnings)


def quality_worker(a, replies):
    try:
        if provider(a) == "yandex":
            result = resolution([a.terms])
        elif provider(a) == "turkanime":
            result = "1080p / 360p"
        elif provider(a) in EXTRA:
            result = extra_quality(extra_videos(a))
        elif provider(a) == "adonis":
            result = resolution(quality for _, quality, _ in sources(a))
        else:
            folders, videos = depo_content(a.url)
            result = resolution(
                [v.name for v in videos] + [name for _, name, _ in folders]
            )
            if not videos and result == "Belirsiz":
                result = "Klasör seç"
    except Exception:
        result = "Okunamadı"
    replies.put((a.url, result))


def fetch_view(mode, anime, source, out, english=False, force=False):
    # Only the main thread draws. A view receives its own queue, so late
    # replies cannot replace a different series or a newer selection.
    try:
        if mode == "catalog":
            rows, warning = unified_catalog(
                force, english, lambda items: out.put(("partial", items, ""))
            )
            out.put((mode, rows, warning))
            return
        elif provider(anime) == "yandex":
            src = ("Yandex Disk", resolution([anime.terms]), anime.url)
            out.put(("episodes", (src, episodes(src)), ""))
            return
        elif provider(anime) == "turkanime":
            if mode == "episodes":
                out.put(("episodes", (source, turkanime_episodes(anime, source)), ""))
            else:
                out.put(("sources", turkanime_sources(anime), ""))
            return
        elif provider(anime) in EXTRA:
            videos = extra_videos(anime)
            host = "Internet Archive" if provider(anime) == "ia" else "MediaFire"
            out.put(("episodes", ((host, "", anime.url), videos), ""))
            return
        elif provider(anime) == "depo":
            depo_view(mode, source, out)
            return
        else:
            options = sources(anime)
            if mode == "episodes":
                if source not in options:
                    same = [s for s in options if s[:2] == source[:2]]
                    if len(same) != 1:
                        out.put(("sources", options, "Kaynak değişti. Tekrar seç."))
                        return
                    source = same[0]
                result = (source, episodes(source))
            else:
                result = options
        out.put((mode, result, ""))
    except Exception as e:
        out.put((mode, None, error(e)))
