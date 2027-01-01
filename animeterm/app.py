import curses
import hashlib
import queue
import re
import shutil
import threading
import time
from pathlib import Path

from . import config as cfg_mod
from .archive import EXTRA, live_archive_search, video_tag
from .catalog import catalog_changes, fetch_view, quality_worker
from .core import (
    BOOKMARKS,
    ERRORS,
    REFRESH,
    SITES,
    clip,
    columns,
    favorites,
    filename,
    norm,
    provider,
    relevance,
    resolution,
    save_json,
    selection,
    size,
    total_size,
)
from .desk import Desk
from .discovery import series
from .language import LANG_FILE, LANG_ORDER, LANGS, tr_meta, tr_text
from .media import episode_info
from .storage import check_space, current_drive, free_bytes, scan_usb

SUB_FILTERS = ("all", "tr", "en", "dub")
SORT_MODES = ("default", "score", "hd", "new")


def theme():
    palette = [
        (117, 234),
        (121, 234),
        (231, 55),
        (16, 123),
        (105, 234),
        (222, 234),
        (231, 234),
        (147, 235),
        (218, 234),
        (231, 237),
        (159, 237),
        (16, 215),
        (231, 62),
        (231, 235),
        (213, 235),
        (222, 235),
        (141, 235),
        (81, 235),
        (16, 121),
        (252, 234),
        (231, 97),
        (230, 235),
    ]
    if curses.COLORS < 256:
        palette = [
            (6, -1),
            (2, -1),
            (7, 5),
            (0, 6),
            (4, -1),
            (3, -1),
            (7, -1),
            (6, -1),
            (5, -1),
            (7, 4),
            (6, 4),
            (0, 3),
            (7, 4),
            (7, -1),
            (5, -1),
            (3, -1),
            (5, -1),
            (6, -1),
            (0, 2),
            (7, -1),
            (7, 5),
            (7, -1),
        ]
    for i, pair in enumerate(palette, 1):
        curses.init_pair(i, *pair)


class Browser(Desk):
    def __init__(self, screen, root, initial, english=False):
        self.english = english
        self.sub_filter = "all"
        self.sort_mode = "default"
        self.stars = favorites()
        self.only_stars = False
        self.hd_only = False
        self.setup()
        self.section = None
        self.sections = []
        self.win = screen
        self.width = 80
        self.root = root
        self.quality = {}
        self.quality_queue = queue.Queue()
        self.inflight = set()
        self.quality_after = 0
        self.live_queue = queue.Queue()
        self.live_busy = False
        self.last_search = ""
        self.limit = 15
        self.trail = []
        self.initial = initial
        self.mode = "catalog"
        self.rows = []
        self.options = []
        self.files = []
        self.anime = self.source = None
        self.query = self.buf = self.note = self.problem = ""
        self.new = set()
        self.new_files = set()
        self.page = self.saved_page = 0
        self.pending = None
        self.next_check = 0
        self.checked = self.catalog_time = ""
        self.chosen = []
        self.picking = False
        self.drives = []
        self.drive = None
        self.scan_at = 0
        self.usb_error = ""
        self.ask_target = False
        self.cursor = -1
        self.choices = {}
        self.hits = []
        self.side = 0
        self.results = []
        self.marked = set()
        self.lang = self.cfg.get("lang", "tr")
        try:
            saved = LANG_FILE.read_text(encoding="utf-8").strip()
            if saved in LANGS and saved != self.lang and not cfg_mod.CONFIG_FILE.exists():
                self.lang = saved
        except OSError:
            pass
        self.colors = False
        if screen:
            screen.timeout(150)
            if hasattr(curses, "set_escdelay"):
                curses.set_escdelay(55)
            curses.mousemask(
                curses.BUTTON1_CLICKED
                | curses.BUTTON4_PRESSED
                | getattr(curses, "BUTTON5_PRESSED", 0)
            )
            curses.mouseinterval(110)
            self.colors = curses.has_colors() and curses.COLOR_PAIRS > 22
            if self.colors:
                theme()
                screen.bkgd(" ", curses.color_pair(7))

    def refresh(self, force=False):
        if not self.pending:
            self.pending = queue.Queue()
            threading.Thread(
                target=fetch_view,
                args=(
                    self.mode,
                    self.anime,
                    self.source,
                    self.pending,
                    self.english,
                    force,
                ),
                daemon=True,
            ).start()

    @property
    def site(self):
        return provider(self.anime) if self.anime else None

    def quality_tick(self):
        now = time.monotonic()
        changed = False
        while not self.live_queue.empty():
            new_rows, err_msg = self.live_queue.get()
            self.live_busy = False
            if new_rows:
                known = {a.url for a in self.rows}
                added = [a for a in new_rows if a.url not in known]
                if added:
                    self.rows = sorted(
                        self.rows + added,
                        key=lambda a: (norm(a.title), a.sub != "TR"),
                    )
                    self.note = self.t("live_found", count=len(added))
                else:
                    self.note = self.t("live_none")
            else:
                self.note = err_msg or self.t("live_none")
            changed = True
        while not self.quality_queue.empty():
            url, value = self.quality_queue.get()
            self.inflight.discard(url)
            self.quality[url] = (value, now)
            self.checked_at[url] = time.strftime("%H:%M:%S")
            changed = True
        if (
            self.mode != "catalog"
            or not self.results
            or not self.win
            or now < self.quality_after
        ):
            return changed
        start = self.page * self.limit
        candidates = (
            self.results[start : start + min(6, self.limit)]
            if len(self.buf or self.query) >= 2
            else []
        )
        if 0 <= self.cursor < len(self.results):
            chosen = self.results[self.cursor]
            height, width = self.win.getmaxyx()
            if self.cfg.get("anilist_enrich") and not chosen.score:
                enriched = self.anilist.request(chosen.title, enabled=True)
                if enriched and enriched.get("cover") and not chosen.cover:
                    chosen.cover = enriched["cover"]
            if self.colors and height >= 32 and width >= 106:
                self.covers.preview(chosen)
            candidates = (
                [chosen]
                + (
                    []
                    if chosen.sub == "EN"
                    else [
                        a for a in self.results if norm(a.title) == norm(chosen.title)
                    ]
                )
                + candidates
            )
        for a in candidates:
            if len(self.inflight) >= 3:
                break
            if provider(a) == "yandex":
                continue
            if a.url in self.inflight or (
                a.url in self.quality and now - self.quality[a.url][1] < REFRESH
            ):
                continue
            self.inflight.add(a.url)
            threading.Thread(
                target=quality_worker, args=(a, self.quality_queue), daemon=True
            ).start()
            changed = True
        return changed

    def quality_label(self, a):
        if a.url in self.quality:
            return (
                self.quality[a.url][0]
                if self.quality[a.url][0] not in ("Okunamadı", "Belirsiz")
                else video_tag(a) or self.quality[a.url][0]
            )
        if provider(a) == "yandex":
            return resolution([a.terms])
        return video_tag(a) or ("…" if a.url in self.inflight else "—")

    def switch(self, mode, branch=None):
        returning = mode == "catalog" and self.mode != "catalog"
        if self.mode == "catalog" and mode == "sources":
            self.last_search = self.buf if not self.buf.isdecimal() else ""
        self.cursor = -1
        self.mode = mode
        self.sections = []
        self.section = None
        self.marked.clear()
        if mode == "catalog":
            self.trail.clear()
        elif mode == "sources":
            self.source = None
            if self.site == "depo":
                self.source = branch or ("Google Drive", self.t("archive"), self.anime.url)
        if self.site == "depo" and mode != "catalog":
            self.files = []
        self.page = self.saved_page if mode == "catalog" else 0
        self.pending = None
        self.note = self.problem = self.buf = ""
        if returning:
            self.buf = self.last_search
            self.cursor = next(
                (
                    i
                    for i, a in enumerate(self.matches())
                    if self.anime and a.url == self.anime.url
                ),
                -1,
            )
        self.checked = self.catalog_time if mode == "catalog" else ""
        self.chosen = []
        self.picking = False
        if mode != "catalog":
            self.files = []
            self.new_files.clear()
        if mode == "sources":
            self.options = []
        self.refresh()

    def receive(self):
        mode, result, message = self.pending.get()
        if mode == "partial":
            if not self.catalog_time:
                anchor = self.row_id(self.cursor) if self.cursor >= 0 else None
                self.rows = result
                if self.initial:
                    self.buf, self.initial = self.initial, ""
                if anchor:
                    ids = self.row_ids()
                    self.cursor = ids.index(anchor) if anchor in ids else -1
            return
        self.pending = None
        anchor = self.row_id(self.cursor) if self.cursor >= 0 else None
        self.next_check = time.monotonic() + REFRESH
        if result is None:
            self.problem = f"{message} · {self.t('press_refresh')}"
            return
        self.checked = time.strftime("%H:%M:%S")
        self.problem = ""
        self.mode = mode
        if mode == "catalog":
            previous = {a.url: a.count for a in self.rows} if self.catalog_time else {}
            self.problem = message
            for name in ("english", "adonis", "depo", "yandex", "ia"):
                subset = [
                    a
                    for a in result
                    if ("english" if a.sub == "EN" else provider(a)) == name
                ]
                if subset:
                    self.new.update(catalog_changes(subset, name))
            if previous:
                known_sites = {provider(a) for a in self.rows}
                self.new.update(
                    a.url
                    for a in result
                    if provider(a) in known_sites and previous.get(a.url) != a.count
                )
            self.rows = result
            self.new.intersection_update(a.url for a in result)
            self.catalog_time = self.checked
            if self.initial:
                cmd, self.initial = self.initial, ""
                if self.win:
                    self.buf = cmd
                else:
                    self.query = cmd
        elif mode == "sources":
            self.options = result
            self.checked_at[self.anime.url] = self.checked
            if message:
                self.note = message
                self.page = 0
            elif len(result) == 1 and self.site == "adonis":
                self.source = result[0]
                self.switch("episodes")
        else:
            self.source, items = result
            sections = sorted({v.section for v in items})
            if len(sections) > 1 and self.section not in sections:
                self.sections = sections
                self.section = None
                self.options = [(self.t("folder_label"), s or "/", s) for s in sections]
                self.mode = "sources"
                self.files = []
                self.cursor = -1
                self.page = 0
                self.next_check = float("inf")
                return
            if self.section is not None:
                items = [v for v in items if v.section == self.section]
                if not items:
                    self.switch("sources")
                    return
            names = {v.name for v in items}
            if self.files:
                self.new_files.update(names - {v.name for v in self.files})
            self.files = items
            self.checked_at[self.anime.url] = self.checked
            self.marked.intersection_update(names)
            self.new_files.intersection_update(names)
        if anchor is not None:
            self.cursor = -1
            if self.mode == mode:
                entries = self.row_ids()
                if anchor in entries:
                    self.cursor = entries.index(anchor)
                    self.page = self.cursor // self.limit

    def row_ids(self):
        if self.mode == "catalog":
            return [a.url for a in self.matches()]
        if self.mode == "sources":
            return self.options
        return [v.name for v in self.files]

    def row_id(self, index):
        entries = self.row_ids()
        return entries[index] if index < len(entries) else None

    def _score_val(self, a):
        try:
            return float((a.score or "0").replace(",", "."))
        except ValueError:
            return 0.0

    def _res_val(self, a):
        q = self.quality_label(a)
        m = re.findall(r"(4320|2160|1440|1080|900|720|576|540|480|360|240)p", q)
        return max((int(n) for n in m), default=0)

    def raw_matches(self):
        pool = self.rows
        if self.sub_filter == "tr":
            pool = [a for a in pool if a.sub in ("TR", "TR DUB")]
        elif self.sub_filter == "en":
            pool = [a for a in pool if a.sub in ("EN", "DUAL")]
        elif self.sub_filter == "dub":
            pool = [a for a in pool if a.sub in ("EN DUB", "DUAL", "TR DUB")]
        if self.only_stars:
            pool = [a for a in pool if a.url in self.stars]
        if self.hd_only:
            pool = [
                a
                for a in pool
                if re.search(r"(1080|1440|2160|4320)p", self.quality_label(a))
            ]

        text = self.buf if self.win and self.buf else self.query
        if text == "yeni":
            return [a for a in pool if a.url in self.new]
        key = norm(text)
        if not key:
            matched = list(pool)
        elif self.win and text.isdecimal():
            matched = list(pool)
        elif text.isdecimal() and 1 <= int(text) <= len(pool):
            return [pool[int(text) - 1]]
        else:
            ranked = [(relevance(key, a.title, a.alt, a.terms), a) for a in pool]
            ranked.sort(key=lambda item: -item[0])
            matched = [a for score, a in ranked if score]
        if self.sort_mode == "score" and not key:
            matched.sort(key=lambda a: (-self._score_val(a), norm(a.title)))
        elif self.sort_mode == "hd" and not key:
            matched.sort(key=lambda a: (-self._res_val(a), norm(a.title)))
        elif self.sort_mode == "new" and not key:
            matched.sort(key=lambda a: (a.url not in self.new, norm(a.title)))
        return matched

    def poll_usb(self, force=False):
        def scan():
            try:
                return scan_usb(), ""
            except ERRORS:
                return [], self.t("usb_err")

        if force:
            self.scans = queue.Queue()
            self.scanning = False
            drives, issue = scan()
        elif not self.scans.empty():
            drives, issue = self.scans.get()
            self.scanning = False
        else:
            if not self.scanning and time.monotonic() >= self.scan_at:
                self.scanning = True
                self.scan_at = time.monotonic() + 2
                threading.Thread(
                    target=lambda q: q.put(scan()), args=(self.scans,), daemon=True
                ).start()
            return False
        changed = self.drives != drives or issue != self.usb_error
        self.drives, self.usb_error = drives, issue
        if (
            self.chosen
            and not self.ask_target
            and self.drive
            and self.drive not in drives
        ):
            self.ask_target = True
            self.drive = None
            self.buf = ""
            self.cursor = -1
            self.note = self.t("usb_removed")
        elif changed and self.ask_target:
            self.buf = ""
            self.cursor = -1
            self.note = self.t("usb_updated")
        return changed or bool(self.chosen and self.ask_target and self.note)

    def target_view(self):
        total = total_size(self.chosen)
        title = f"{self.t('where_to_dl')} / {len(self.chosen)} {self.t('video_word')} · {total}"
        lines = [
            (
                columns(
                    f"  1   {self.t('computer')}",
                    f"{size(free_bytes(self.root))} {self.t('free')}",
                    self.width,
                ),
                True,
            ),
            ("      " + str(self.root), False),
        ]
        self.choices = {0: "1"}
        for n, drive in enumerate(self.drives, 2):
            status = self.t("mount_on_select")
            if drive.boot:
                status = self.t("boot_usb")
            elif drive.readonly:
                status = self.t("readonly_usb")
            elif drive.mount:
                try:
                    status = (
                        f"{size(shutil.disk_usage(drive.mount).free)} {self.t('free')}"
                    )
                except OSError:
                    status = self.t("no_access")
            enabled = not (drive.boot or drive.readonly)
            if enabled:
                self.choices[len(lines)] = str(n)
            num = f"{n:3}" if enabled else "  ×"
            lines.append(
                (columns(f"{num}   USB · {drive.name}", status, self.width), enabled)
            )
            lines.append(
                (f"      {drive.fs.upper()}   {drive.mount or drive.device}", False)
            )
        if not self.drives:
            lines += [
                ("", False),
                (self.usb_error or ("  " + self.t("waiting_usb")), False),
                ("      " + self.t("plug_usb"), False),
            ]
        return title, lines, "", self.t("pick_target")

    def view(self):
        h, w = self.win.getmaxyx() if self.win else (26, 100)
        self.side = 34 if w >= 106 and not self.chosen else 0
        self.width = max(22, w - self.side - 8)
        self.choices = {}
        if self.chosen:
            if self.ask_target:
                return self.target_view()
            title = f"{self.t('confirm_dl')} / {self.anime.title}"
            name = f"USB · {self.drive.name}" if self.drive else self.t("computer")
            lines = [
                (columns(name, total_size(self.chosen), self.width), True),
                (str(self.folder), False),
                ("", False),
            ]
            ranges, gaps = episode_info(self.files)
            lines.append(
                (
                    f"{size(free_bytes(self.folder))} {self.t('free')} · {self.t('open_folder_only')}",
                    True,
                )
            )
            if self.drive and self.drive.fs.lower() in (
                "fat",
                "vfat",
                "fat32",
                "msdos",
            ):
                lines.append((self.t("fat32_warn"), False))
            lines.append((f"{self.t('folder_range')}  {ranges or '?'}", False))
            if gaps:
                lines.append((f"{self.t('possible_gaps')}  {gaps}", True))
            if self.site in EXTRA:
                lines.append((self.anime.state, True))
            if self.source[0] == "Google Drive":
                lines.append((self.t("drive_scan_warn"), False))
            lines.append((f"{self.t('selected_videos')} · {len(self.chosen)}", True))
            lines.extend((v.name.removeprefix("[Adonis] "), False) for v in self.chosen)
            return title, lines, "", self.t("review_queue")
        if self.mode == "catalog":
            found = self.results = self.matches()
            title = f"{self.t('catalog_word')} / {len(found)} {self.t('entries')}"
            if self.english:
                title = f"{self.t('subs_en')} {self.t('sub_suffix')} / {len(found)}"
            elif self.width >= 66:
                title += " · " + self.t("site_res")
            if self.only_stars:
                title += " ★"
            if self.hd_only:
                title += " 1080p+"
            if self.query:
                title += " · " + self.query
            if self.new:
                title += f" ★ {len(self.new)} {self.t('updates_word')}"
            lines = []
            if (
                not self.win
                and (self.query and self.query != "yeni")
                and len(found) <= 6
            ):
                for a in found:
                    if a.url not in self.quality:
                        q = queue.Queue()
                        quality_worker(a, q)
                        self.quality[a.url] = (q.get()[1], time.monotonic())
            if self.win:
                self.limit = max(1, h - 14)
                if 0 <= self.cursor < len(found):
                    self.page = self.cursor // self.limit
                self.page = min(self.page, max(0, (len(found) - 1) // self.limit))
            for i, a in enumerate(found, 1):
                if self.win and (i - 1) // self.limit != self.page:
                    lines.append(("", False))
                    continue
                mark = a.url in self.new or a.url in self.stars
                num = self.buf if self.buf.isdecimal() and len(found) == 1 else i
                left = (
                    f"{num:>3}  "
                    + ("★ " if a.url in self.stars else "◆ " if mark else "")
                    + a.title
                )
                if a.url in self.groups_by_url:
                    left = f"{i:>3}  ×{len(self.groups_by_url[a.url])} " + series(
                        a.title
                    )
                src = {
                    "adonis": "Adonis",
                    "depo": "Depo",
                    "ia": self.t("archive"),
                    "cinnet": "Cinnet",
                    "yandex": "Yandex",
                    "turkanime": "TAnime",
                }[provider(a)]
                quality = self.tr_meta(self.quality_label(a))
                label = f"{a.sub} {self.t('sub_suffix')}"
                if a.state == "Altyazı belirsiz":
                    label += "?"
                meta = f"{label:<11} {src:<7} {quality:>7}"
                if self.width >= 87:
                    audio = a.genres.split(" · ")[-1] if a.sub == "EN" else a.count
                    meta = f"{clip(self.tr_meta(audio), 12):>12}  " + meta
                lines.append((columns(left, meta, self.width), mark))
            hint = ""
            prompt = self.t("search_ph")
        elif self.mode == "sources":
            title = self.anime.title + (
                f" / {self.t('select_folder')}"
                if self.site == "depo" or self.sections
                else f" / {self.t('choose_source')}"
            )
            lines = [
                (
                    columns(f"{i:3}   {quality}", host, self.width)
                    if self.site == "depo" or self.sections
                    else columns(f"{i:3}   {host}", quality, self.width),
                    False,
                )
                for i, (host, quality, _) in enumerate(self.options, 1)
            ]
            hint = ""
            prompt = self.t("choose_source")
        else:
            quality = resolution([self.source[1]] + [v.name for v in self.files])
            title = f"{self.anime.title} / {len(self.files)} {self.t('video_word')} · {quality} {self.source[0]}"
            lines = []
            for i, v in enumerate(self.files, 1):
                short = v.name.removeprefix("[Adonis] ").removeprefix(
                    self.anime.title + " - "
                )
                if self.site == "depo":
                    short = re.sub(r"^(?:\[[^]]+\]\s*)+", "", short)
                short = re.sub(r"\s*(?:\[[^]]+\])+\.[a-zA-Z0-9]+$", "", short).replace(
                    "_", "  "
                )
                marked = v.name in self.new_files
                tick = "✓" if v.name in self.marked else "□"
                short = re.sub(r"^0*" + str(i) + r"\s+", "", short)
                left = f"{i:3}  {tick}  " + ("★ " if marked else "") + short
                marked = marked or v.name in self.marked
                quality = resolution([v.name])
                if quality == "Belirsiz":
                    quality = resolution([self.source[1]])
                right = (
                    f"{quality}   {size(v.size)}" if self.width >= 52 else size(v.size)
                )
                lines.append((columns(left, right, self.width), marked))
            hint = ""
            prompt = self.t("ep_tip")
            if self.new_files:
                title = f"★ {len(self.new_files)} {self.t('new')} · " + title
        self.choices = {i: str(i + 1) for i in range(len(lines))}
        if not lines and self.pending:
            lines = [("  " + self.t("loading"), True)]
        elif not lines and self.mode == "catalog":
            empty = self.t("no_results")
            if self.only_stars:
                empty = self.t("no_favs")
            elif self.hd_only:
                empty = self.t("no_hd")
            elif self.query == "yeni":
                empty = self.t("no_new")
            lines = [("  " + empty, True)]
        return title, lines, hint, prompt

    @property
    def folder(self):
        base = Path(self.drive.mount) / "Anime" if self.drive else self.root
        if self.site in EXTRA:
            part = (
                filename(self.anime.title)
                .encode("utf-8")[:156]
                .decode("utf-8", "ignore")
            )
            suffix = (
                " - " + hashlib.sha256(self.anime.url.encode()).hexdigest()[:8]
                if self.anime.sub == "EN" and self.anime.state != "EN subs"
                else ""
            )
            if self.section:
                suffix += "-" + hashlib.sha256(self.section.encode()).hexdigest()[:8]
            return base / filename(
                ("EN - " if self.anime.sub == "EN" else "")
                + SITES[self.site]
                + " - "
                + part
                + suffix
            )
        if self.site == "yandex":
            return base / filename("TR - Yandex - " + self.anime.title)
        if self.site == "depo":
            base = base / "Anime Deposu" if not self.drive else base
            suffix = " - " + self.source[1] if self.trail and self.source else ""
            return base / filename(
                ("Depo - " if self.drive else "") + self.anime.title + suffix
            )
        return base / filename(
            self.anime.title + (" - " + self.section if self.section else "")
        )

    def t(self, key, **fmt):
        return tr_text(self.lang, key, **fmt)

    def tr_meta(self, text):
        return tr_meta(self.lang, text)

    def pick_language(self):
        if not self.win:
            return
        win = self.win
        h, w = win.getmaxyx()
        idx = next((i for i, (c, _) in enumerate(LANG_ORDER) if c == self.lang), 0)
        bw = min(w - 4, 38)
        bh = len(LANG_ORDER) + 6
        by = max(1, (h - bh) // 2)
        bx = max(1, (w - bw) // 2)
        while True:

            def style(n, bold=False):
                a = (
                    curses.color_pair(n)
                    if self.colors
                    else (curses.A_REVERSE if n in (4,) else 0)
                )
                return a | (curses.A_BOLD if bold else 0)

            try:
                win.addstr(by, bx, "╭" + "─" * (bw - 2) + "╮", style(5))
                title = " " + self.t("lang_menu") + " "
                win.addstr(by, bx + 2, clip(title, bw - 4), style(1, True))
                for ry in range(by + 1, by + bh - 1):
                    win.addstr(ry, bx, "│" + " " * (bw - 2) + "│", style(5))
                for i, (code, label) in enumerate(LANG_ORDER):
                    marker = "●" if code == self.lang else "○"
                    row = f"  {marker}  {label:<20} [{code}]"
                    row = clip(row, bw - 4).ljust(bw - 4)
                    win.addstr(
                        by + 2 + i,
                        bx + 2,
                        row,
                        style(4, True) if i == idx else style(7, False),
                    )
                hint = clip(self.t("lang_hint"), bw - 4)
                win.addstr(by + bh - 2, bx + 2, hint, style(8))
                win.addstr(by + bh - 1, bx, "╰" + "─" * (bw - 2) + "╯", style(5))
                curses.curs_set(0)
            except curses.error:
                pass
            win.refresh()
            try:
                k = win.get_wch()
            except curses.error:
                continue
            if k == curses.KEY_UP:
                idx = (idx - 1) % len(LANG_ORDER)
            elif k == curses.KEY_DOWN:
                idx = (idx + 1) % len(LANG_ORDER)
            elif k in ("\n", "\r", curses.KEY_ENTER):
                code, label = LANG_ORDER[idx]
                self.lang = code
                self.cfg["lang"] = code
                cfg_mod.save(self.cfg)
                try:
                    LANG_FILE.parent.mkdir(parents=True, exist_ok=True)
                    LANG_FILE.write_text(code, encoding="utf-8")
                except OSError:
                    pass
                self.note = self.t("lang_changed") + label
                return
            elif k in ("\x1b", "q", "Q", curses.KEY_F7):
                return

    def choose_target(self, cmd):
        key = norm(cmd)
        if key in ("geri", "iptal", "h", "hayir"):
            self.chosen = []
            self.page = self.preconfirm
            self.ask_target = False
            self.drive = None
            return
        if key == "yenile":
            self.poll_usb(True)
            return
        if key in ("1", "pc", "bilgisayar"):
            drive = None
        elif key == "usb" and len(self.drives) == 1:
            drive = self.drives[0]
        elif cmd.isdecimal() and 2 <= int(cmd) <= len(self.drives) + 1:
            drive = self.drives[int(cmd) - 2]
        else:
            raise ValueError(
                "Bilgisayar için 1, USB için listede görünen numarayı gir."
            )
        if drive:
            drive = current_drive(drive, mount=True)
        if drive and (Path(drive.mount) / "Anime").is_symlink():
            raise ValueError("USB üzerindeki Anime klasörü bir bağlantı.")
        self.drive = drive
        check_space(self.folder, self.chosen, drive)
        self.page = 0
        self.ask_target = False

    def command(self, cmd):
        key = norm(cmd)
        self.note = ""
        if key in ("q", "cikis"):
            raise SystemExit
        if self.chosen:
            if self.ask_target:
                self.choose_target(cmd)
                return
            if key == "geri":
                self.ask_target = True
                self.page = 0
                return
            try:
                if key in ("e", "evet"):
                    self.transfer()
                    self.marked.clear()
            finally:
                self.chosen = []
                self.page = self.preconfirm
                self.drive = None
            return
        if key == "yenile":
            self.refresh()
            return
        if key in ("geri", "liste"):
            if self.picking:
                self.picking = False
            elif self.mode != "catalog":
                if self.site == "depo" and self.trail:
                    self.switch("sources", self.trail.pop())
                else:
                    self.switch("catalog")
            else:
                self.query = ""
                self.page = 0
            return
        if cmd in ("<", ">") or (not cmd and self.mode == "catalog"):
            self.page = (self.page + (-1 if cmd == "<" else 1)) % self.pages
            return
        if self.mode == "catalog":
            if not self.rows:
                self.initial = cmd
                return
            found = self.matches()
            if cmd.isdecimal() and 1 <= int(cmd) <= len(found):
                self.anime = found[int(cmd) - 1]
            else:
                old = self.query
                self.query = "yeni" if key == "yeni" else cmd
                found = self.matches()
                if not found:
                    self.note = (
                        self.t("no_new") if key == "yeni" else self.t("no_match")
                    )
                    self.query = old
                    return
                if len(found) != 1 or key == "yeni":
                    self.page = 0
                    return
                self.anime = found[0]
                self.query = old
            self.saved_page = self.page
            self.switch("sources")
        elif self.mode == "sources":
            if not self.options:
                return
            cmd = cmd or "1"
            if not cmd.isdecimal() or not 1 <= int(cmd) <= len(self.options):
                raise ValueError("Listeden bir kaynak numarası seç.")
            option = self.options[int(cmd) - 1]
            if self.sections:
                self.mode = "episodes"
                self.section = option[2]
                self.sections = []
                self.page = 0
                self.refresh()
                return
            if self.site == "depo":
                self.trail.append(self.source)
                if option[0] in ("Klasör", self.t("folder_label")):
                    self.switch("sources", option)
                    return
            self.source = option
            self.switch("episodes")
        elif key == "kaynak":
            self.switch("sources", self.trail.pop() if self.trail else None)
        elif self.files:
            if not cmd:
                self.page = (self.page + 1) % self.pages
                return
            if norm(cmd.split()[0]) == "indir":
                cmd = cmd.partition(" ")[2].strip()
                if not cmd:
                    self.picking = True
                    return
            self.chosen = [self.files[i] for i in selection(cmd, len(self.files))]
            self.picking = False
            self.preconfirm, self.page = self.page, 0
            self.drive = None
            self.ask_target = True
            self.poll_usb()

    def handle(self, k):
        if k == curses.KEY_MOUSE:
            try:
                _, x, y, _, event = curses.getmouse()
            except curses.error:
                return
            if event & curses.BUTTON4_PRESSED:
                k = curses.KEY_UP
            elif event & getattr(curses, "BUTTON5_PRESSED", 0):
                k = curses.KEY_DOWN
            elif event & (curses.BUTTON1_CLICKED | curses.BUTTON1_PRESSED):
                k = next(
                    (
                        action
                        for row, l, r, action in self.hits
                        if y == row and l <= x < r
                    ),
                    None,
                )
                if isinstance(k, tuple):
                    self.cursor = k[1]
                    if not self.overlay and self.mode == "episodes" and not self.chosen:
                        k = " "
                    else:
                        return
                if k is None:
                    return
            else:
                return
        if k == curses.KEY_F10:
            raise SystemExit
        if self.win and (self.win.getmaxyx()[0] < 16 or self.win.getmaxyx()[1] < 48):
            return
        if k == curses.KEY_F1:
            self.panel("" if self.overlay == "help" else "help")
            return
        if k in (curses.KEY_F6, "\x0c"):
            if self.overlay == "library":
                self.panel("")
            else:
                self.open_library()
            return
        if k in (curses.KEY_F11, "\x04"):
            self.panel("" if self.overlay == "queue" else "queue")
            return
        if k == "\x10" and not self.overlay:
            self.open_settings()
            return
        if self.overlay:
            return self.overlay_key(k)
        if self.mode == "catalog" and k in (
            curses.KEY_F2,
            "\x06",
            "\x13",
            curses.KEY_F12,
            curses.KEY_F4,
            curses.KEY_F8,
            curses.KEY_F9,
        ):
            if k == "\x06":
                q = self.buf.strip()
                if len(q) < 2:
                    self.note = self.t("live_need_query")
                    return
                if not self.live_busy:
                    self.live_busy = True
                    self.note = self.t("live_searching")

                    def _run_live(term, out_q):
                        try:
                            out_q.put((live_archive_search(term), ""))
                        except ERRORS as exc:
                            out_q.put(([], str(exc)[:80]))

                    threading.Thread(
                        target=_run_live, args=(q, self.live_queue), daemon=True
                    ).start()
                return
            if k == curses.KEY_F2:
                idx = SUB_FILTERS.index(self.sub_filter)
                self.sub_filter = SUB_FILTERS[(idx + 1) % len(SUB_FILTERS)]
                self.group = ""
                self.cursor = -1
                self.page = 0
                self.note = self.t(
                    {
                        "all": "subs_all",
                        "tr": "subs_tr",
                        "en": "subs_en",
                        "dub": "subs_dub",
                    }[self.sub_filter]
                )
                return
            if k in ("\x13", curses.KEY_F12):
                idx = SORT_MODES.index(self.sort_mode)
                self.sort_mode = SORT_MODES[(idx + 1) % len(SORT_MODES)]
                self.group = ""
                self.cursor = -1
                self.page = 0
                self.note = f"{self.t('sort_label')}: {self.t('sort_' + self.sort_mode)}"
                return
            if k == curses.KEY_F8:
                if self.cursor not in self.choices:
                    return
                url = self.results[self.cursor].url
                updated = self.stars ^ {url}
                save_json(BOOKMARKS, sorted(updated))
                self.stars = updated
                self.note = "★ +" if url in updated else "★ −"
                return
            self.group = ""
            if k == curses.KEY_F9:
                self.only_stars = not self.only_stars
                self.buf = self.query = ""
            else:
                self.hd_only = not self.hd_only
            self.page = 0
            self.cursor = -1
            return
        catalog = self.mode == "catalog"
        episodes = self.mode == "episodes" and not self.chosen
        self.note = ""
        if k == "\x1b":
            if catalog and self.group:
                self.group = ""
                self.cursor = self.group_cursor
                self.page = self.cursor // self.limit
            elif self.buf:
                self.buf = ""
                self.cursor = -1
                self.page = 0
            elif catalog and (self.hd_only or self.only_stars):
                self.only_stars = self.hd_only = False
                self.cursor = -1
                self.page = 0
            elif episodes and self.marked:
                self.marked.clear()
                self.picking = False
            else:
                self.cursor = -1
                self.command("geri")
            return
        if k in ("\n", "\r", curses.KEY_ENTER):
            if self.chosen and not self.ask_target:
                self.command("evet")
                return
            cmd = self.buf.strip()
            if catalog and self.win:
                if norm(cmd) not in (
                    "q",
                    "cikis",
                    "liste",
                    "geri",
                    "yenile",
                    "yeni",
                ) and cmd not in ("<", ">"):
                    if self.cursor not in self.choices:
                        self.note = self.t("no_match")
                        return
                    self.open_result()
                    return
            if not cmd and episodes and self.marked:
                cmd = ",".join(
                    str(i + 1)
                    for i, v in enumerate(self.files)
                    if v.name in self.marked
                )
            elif not cmd and self.cursor in self.choices:
                cmd = self.choices[self.cursor]
            self.cursor = -1
            self.buf = ""
            self.command(cmd)
            return
        if k == "\t" and catalog and self.cursor in self.choices:
            self.buf = (
                series(self.results[self.cursor].title)
                if self.results[self.cursor].url in self.groups_by_url
                else self.results[self.cursor].title
            )
            self.cursor = self.page = 0
        elif k in (curses.KEY_BACKSPACE, "\x7f", "\b", "\x15"):
            self.buf = "" if k == "\x15" else self.buf[:-1]
            self.cursor = -1
            self.page = 0
        elif k == curses.KEY_F7:
            self.pick_language()
        elif k == curses.KEY_F5:
            if self.sections:
                self.switch("sources")
                return
            self.quality.clear()
            self.poll_usb(True)
            if not self.chosen:
                self.refresh(force=True)
        elif k == curses.KEY_F3 and catalog:
            self.group = ""
            self.query = "" if self.query == "yeni" else "yeni"
            self.buf = ""
            self.cursor = -1
            self.page = 0
        elif k == curses.KEY_F2 and episodes:
            self.command("kaynak")
        elif k in (curses.KEY_UP, curses.KEY_DOWN) and self.choices:
            keys = list(self.choices)
            step = 1 if k == curses.KEY_DOWN else -1
            self.cursor = keys[(keys.index(self.cursor) + step) % len(keys)]
            self.page = self.cursor // self.limit
            if not catalog:
                self.buf = ""
        elif k in (
            curses.KEY_RIGHT,
            curses.KEY_NPAGE,
            curses.KEY_LEFT,
            curses.KEY_PPAGE,
        ):
            self.cursor = -1
            self.page = (
                self.page + (1 if k in (curses.KEY_RIGHT, curses.KEY_NPAGE) else -1)
            ) % self.pages
        elif episodes and not self.buf and self.files and k in ("a", "A", " "):
            if k == " ":
                self.marked.symmetric_difference_update([self.files[self.cursor].name])
            else:
                self.marked = (
                    set()
                    if len(self.marked) == len(self.files)
                    else {v.name for v in self.files}
                )
        elif self.chosen and not self.ask_target and k in ("h", "H"):
            self.command("h")
        elif self.chosen and not self.ask_target:
            if k in ("e", "E"):
                self.command("evet")
        elif isinstance(k, str) and k.isprintable() and len(self.buf) < 256:
            if catalog:
                self.group = self.query = ""
                self.page = 0
            self.cursor = -1
            self.buf += k
