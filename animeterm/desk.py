import curses as c
import os
import queue
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import config as cfg_mod
from .anilist import AniList
from .core import ERRORS, columns, default_dir, error
from .discovery import Covers, groups, series
from .jobs import Jobs
from .language import LANG_FILE, LANG_ORDER
from .media import inspect_file
from .screen import draw
from .shelf import Shelf


def _progress_bar(pct, width=10):
    filled = int(round(max(0.0, min(100.0, pct)) / 100.0 * width))
    return "█" * filled + "░" * (width - filled)


SETTINGS_FIELDS = (
    "download_dir",
    "lang",
    "max_workers",
    "max_retries",
    "hwdec",
    "anime4k",
    "auto_update",
    "anilist_enrich",
)


class Desk(Shelf):
    def setup(self):
        self.jobs_list = []
        self.overlay = self.overlay_note = self.group = ""
        self.inspect_return = "queue"
        self.groups_by_url = {}
        self.group_count = self.record_count = 0
        self.covers = Covers()
        self.anilist = AniList()
        self.checked_at = {}
        self.scans = queue.Queue()
        self.scanning = False
        self.pages = 1
        self.show_queue = False
        self.player = None
        self.cfg = cfg_mod.load()
        self.enhance = self.cfg.get("anime4k", "balanced") != "off"
        self.editing_setting = False
        self.setting_buf = ""

    def matches(self):
        self.groups_by_url = {}
        if not self.win:
            return self.raw_matches()
        pool = self.raw_matches()
        grouped = groups(pool)
        self.group_count = len(grouped)
        self.record_count = len(pool)
        if self.group:
            return grouped.get(self.group_key, [])
        if self.buf.isdecimal() and 1 <= int(self.buf) <= len(grouped):
            grouped = dict([list(grouped.items())[int(self.buf) - 1]])
            self.record_count = len(next(iter(grouped.values())))
            self.group_count = 1
        self.groups_by_url = {g[0].url: g for g in grouped.values() if len(g) > 1}
        return [g[0] for g in grouped.values()]

    def open_result(self):
        item = self.results[self.cursor]
        if item.url in self.groups_by_url:
            self.group = series(item.title)
            self.group_key = next(iter(groups([item])))
            self.group_cursor = self.cursor
            self.page = self.cursor = 0
            return
        self.anime = item
        self.saved_page = self.page
        self.switch("sources")

    def transfer(self):
        count = self.jobs.submit(self.folder, self.chosen, self.drive)
        self.note = self.t("queue_added", count=count)
        self.show_queue = True

    def open_in_file_manager(self, target):
        target = Path(target)
        try:
            if os.name == "nt":
                os.startfile(str(target))
            elif sys.platform == "darwin":
                subprocess.Popen(
                    ["open", str(target)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            elif shutil.which("xdg-open"):
                subprocess.Popen(
                    ["xdg-open", str(target)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                raise OSError("No file manager found")
            self.overlay_note = self.t("folder_opened")
        except (OSError, subprocess.SubprocessError):
            self.overlay_note = self.t("folder_open_err")

    def panel(self, name):
        if self.overlay:
            self.page, self.cursor, self.buf, self.choices = self.return_to
        self.overlay = name
        self.overlay_note = ""
        self.editing_setting = False
        self.setting_buf = ""
        if name:
            self.return_to = self.page, self.cursor, self.buf, self.choices
            self.page, self.cursor, self.buf, self.choices = 0, 0, "", {}

    def open_settings(self):
        self.cfg = cfg_mod.load()
        self.panel("settings")
        self.cursor = 0

    def _setting_value_label(self, field):
        val = self.cfg.get(field)
        if field == "download_dir":
            return val or str(default_dir())
        if field == "lang":
            return dict(LANG_ORDER).get(val, val)
        if field == "anime4k":
            return self.t("a4k_" + val)
        if isinstance(val, bool):
            return self.t("on") if val else self.t("off")
        return str(val)

    def _cycle_setting(self, field, step=1):
        if field == "lang":
            codes = [code for code, _ in LANG_ORDER]
            idx = codes.index(self.cfg["lang"]) if self.cfg["lang"] in codes else 0
            new_lang = codes[(idx + step) % len(codes)]
            self.cfg["lang"] = new_lang
            self.lang = new_lang
            try:
                LANG_FILE.parent.mkdir(parents=True, exist_ok=True)
                LANG_FILE.write_text(new_lang, encoding="utf-8")
            except OSError:
                pass
        elif field == "max_workers":
            self.cfg["max_workers"] = ((self.cfg["max_workers"] - 1 + step) % 3) + 1
        elif field == "max_retries":
            self.cfg["max_retries"] = (self.cfg["max_retries"] + step) % 6
        elif field == "hwdec":
            modes = cfg_mod.HWDEC_MODES
            idx = modes.index(self.cfg["hwdec"]) if self.cfg["hwdec"] in modes else 0
            self.cfg["hwdec"] = modes[(idx + step) % len(modes)]
        elif field == "anime4k":
            levels = cfg_mod.ANIME4K_LEVELS
            idx = (
                levels.index(self.cfg["anime4k"])
                if self.cfg["anime4k"] in levels
                else 2
            )
            self.cfg["anime4k"] = levels[(idx + step) % len(levels)]
            self.enhance = self.cfg["anime4k"] != "off"
        elif field in ("auto_update", "anilist_enrich"):
            self.cfg[field] = not bool(self.cfg[field])
        cfg_mod.save(self.cfg)
        if hasattr(self, "jobs") and self.jobs:
            self.jobs.configure(
                max_workers=self.cfg["max_workers"],
                max_retries=self.cfg["max_retries"],
            )
        self.overlay_note = self.t("set_saved")

    def buttons(self):
        enter = lambda s: ("Enter", s, "\n")
        back = ("Esc", self.t("back"), "\x1b")
        helpkey = ("F1", self.t("help"), c.KEY_F1)
        quitkey = ("F10", self.t("quit"), c.KEY_F10)
        jobs = ("F11", self.t("queue"), c.KEY_F11)
        move = ("↓", self.t("nav"), c.KEY_DOWN)
        page = ("→", self.t("page"), c.KEY_RIGHT)
        settings_btn = ("^P", self.t("settings"), "\x10")
        other = [jobs, helpkey, settings_btn, quitkey]
        if self.overlay == "settings":
            return [
                [enter(self.t("select")), move, back],
                [helpkey, quitkey],
            ]
        if self.overlay == "library":
            first = [move, back]
            if self.shelf_items:
                first.insert(
                    0,
                    enter(
                        self.t("play")
                        if self.open_folder
                        else self.t("open_folder")
                    ),
                )
            if self.open_folder:
                if self.shelf_items:
                    idx = max(0, min(self.cursor, len(self.shelf_items) - 1))
                    progress = self.watch.get(self.shelf_items[idx])
                    if progress.pos:
                        first[0] = enter(self.t("resume"))
                    elif progress.done:
                        first[0] = enter(self.t("replay"))
                first.insert(1, ("V", self.t("profile"), "v"))
                return [
                    first,
                    [
                        ("I", self.t("inspect"), "i"),
                        ("M", self.t("mark_watched"), "m"),
                        ("R", self.t("reset_pos"), "r"),
                        ("S", self.t("attach_subs"), "s"),
                        ("O", self.t("folder"), "o"),
                        ("X", self.t("delete"), "x"),
                    ],
                ]
            return [
                first,
                [
                    ("S", self.t("attach_subs"), "s"),
                    ("O", self.t("folder"), "o"),
                    ("X", self.t("delete"), "x"),
                    ("F5", self.t("refresh"), c.KEY_F5),
                    quitkey,
                ],
            ]
        if self.overlay == "queue":
            if not self.jobs_list:
                return [[back, helpkey, quitkey]]
            idx = max(0, min(self.cursor, len(self.jobs_list) - 1))
            st = self.jobs_list[idx]["state"]
            act = (
                enter(self.t("inspect"))
                if st == "done"
                else (
                    "Space",
                    self.t("pause")
                    if st in ("waiting", "active")
                    else self.t("resume"),
                    " ",
                )
            )
            return [
                [
                    act,
                    ("D", self.t("delete"), "d"),
                    ("C", self.t("clear_done"), "c"),
                    ("O", self.t("folder"), "o"),
                    back,
                ],
                [
                    ("P", self.t("pause_all"), "p"),
                    ("R", self.t("resume_all"), "r"),
                    helpkey,
                    quitkey,
                ],
            ]
        if self.overlay:
            return [[back, page, jobs, quitkey]]
        if self.chosen:
            return [
                [
                    enter(
                        self.t("select")
                        if self.ask_target
                        else self.t("queue_add")
                    ),
                    back,
                ],
                [move if self.ask_target else page, helpkey, quitkey],
            ]
        if self.mode == "catalog":
            first = [
                enter(self.t("open")),
                ("Tab", self.t("complete"), "\t"),
                move,
                page,
                back,
            ]
            if not self.choices:
                first = [back, ("F5", self.t("refresh"), c.KEY_F5)]
            return [
                first,
                [
                    ("F6", self.t("library"), c.KEY_F6),
                    jobs,
                    helpkey,
                    ("F7", self.t("lang"), c.KEY_F7),
                    settings_btn,
                    quitkey,
                ],
            ]
        if not self.choices:
            return [[back, ("F5", self.t("refresh"), c.KEY_F5)], other]
        if self.mode == "sources":
            return [[enter(self.t("open")), move, back], other]
        return [
            [
                enter(self.t("pick_target")),
                ("Space", self.t("mark"), " "),
                ("A", self.t("select_folder"), "a"),
                back,
            ],
            [("F2", self.t("source"), c.KEY_F2), *other],
        ]

    def overlay_view(self):
        self.choices = {}
        if self.overlay == "library":
            return self.shelf_view()
        if self.overlay == "settings":
            width = self.win.getmaxyx()[1] - 8
            labels = {
                "download_dir": self.t("set_dl_dir"),
                "lang": self.t("set_lang"),
                "max_workers": self.t("set_workers"),
                "max_retries": self.t("set_retries"),
                "hwdec": self.t("set_hwdec"),
                "anime4k": self.t("set_anime4k"),
                "auto_update": self.t("set_auto_upd"),
                "anilist_enrich": self.t("set_anilist"),
            }
            lines = []
            for i, field in enumerate(SETTINGS_FIELDS):
                self.choices[i] = field
                val = (
                    self.setting_buf + "▌"
                    if self.editing_setting and field == "download_dir"
                    else self._setting_value_label(field)
                )
                lines.append((columns(f"{i + 1:2}  {labels[field]}", val, width), False))
            self.cursor = max(0, min(self.cursor, len(lines) - 1))
            hint = (
                self.t("set_dir_prompt") + self.setting_buf
                if self.editing_setting
                else self.t("set_hint")
            )
            return self.t("set_title"), lines, "", hint
        if self.overlay == "help":
            lines = list(self.t("help_lines"))
            self.overlay_note = ""
            return (
                self.t("help"),
                [(s, False) for s in lines],
                "",
                "Esc → " + self.t("back"),
            )
        if self.overlay == "inspect":
            ret_lbl = (
                self.t("library")
                if getattr(self, "inspect_return", "queue") == "library"
                else self.t("queue")
            )
            return (
                "TV / FFprobe",
                [(s, False) for s in self.details],
                "",
                "Esc → " + ret_lbl,
            )
        self.width = self.win.getmaxyx()[1] - 8
        lines = []
        states = {
            "active": self.t("st_active"),
            "waiting": self.t("st_waiting"),
            "paused": self.t("st_paused"),
            "failed": self.t("st_failed"),
            "done": self.t("st_done"),
        }
        for i, r in enumerate(self.jobs_list):
            st = r["state"]
            self.choices[i] = r["id"]
            prog = self.jobs.progress.get(
                r["id"], r["detail"] if st == "done" else ""
            )
            if st == "active":
                pct = self.jobs.progress_pct.get(r["id"])
                if pct is not None:
                    prog = f"{_progress_bar(pct)} {prog}"
            lines.append(
                (
                    columns(
                        states.get(st, st).ljust(12) + r["name"],
                        prog,
                        self.width,
                    ),
                    st == "done",
                )
            )
        if lines:
            self.cursor = max(0, min(self.cursor, len(lines) - 1))
            r = self.jobs_list[self.cursor]
            self.overlay_note = r["detail"] if r["state"] == "failed" else r["folder"]
        else:
            lines = [(self.t("queue_empty"), False)]
        return (
            self.t("queue_title"),
            lines,
            "",
            self.t("queue_hint"),
        )

    def overlay_key(self, k):
        if self.overlay == "library":
            return self.shelf_key(k)
        if self.overlay == "settings":
            if self.editing_setting:
                if k == "\x1b":
                    self.editing_setting = False
                    self.setting_buf = ""
                elif k in ("\n", "\r", c.KEY_ENTER):
                    self.cfg["download_dir"] = self.setting_buf.strip()
                    cfg_mod.save(self.cfg)
                    self.root = (
                        Path(self.cfg["download_dir"]).expanduser().absolute()
                        if self.cfg["download_dir"]
                        else default_dir()
                    )
                    self.editing_setting = False
                    self.setting_buf = ""
                    self.overlay_note = self.t("set_saved")
                elif k in (c.KEY_BACKSPACE, "\x7f", "\b"):
                    self.setting_buf = self.setting_buf[:-1]
                elif isinstance(k, str) and k.isprintable():
                    self.setting_buf += k
                return
            if k in ("\x1b", "\x10"):
                cfg_mod.save(self.cfg)
                self.panel("")
            elif k in (c.KEY_UP, c.KEY_DOWN):
                self.cursor = (
                    self.cursor + (1 if k == c.KEY_DOWN else -1)
                ) % len(SETTINGS_FIELDS)
            elif k in (c.KEY_LEFT, c.KEY_RIGHT, " ", "\n", "\r", c.KEY_ENTER):
                field = SETTINGS_FIELDS[self.cursor]
                if field == "download_dir" and k in ("\n", "\r", c.KEY_ENTER):
                    self.editing_setting = True
                    self.setting_buf = self.cfg.get("download_dir", "")
                elif field != "download_dir":
                    self._cycle_setting(field, -1 if k == c.KEY_LEFT else 1)
            return
        if k == "\x1b":
            if self.overlay == "inspect":
                self.panel(getattr(self, "inspect_return", "queue"))
            else:
                self.panel("")
        elif k in (c.KEY_RIGHT, c.KEY_LEFT, c.KEY_NPAGE, c.KEY_PPAGE):
            self.page = (
                self.page + (1 if k in (c.KEY_RIGHT, c.KEY_NPAGE) else -1)
            ) % self.pages
            self.cursor = self.page * self.limit
        elif self.overlay == "queue" and self.jobs_list:
            row = self.jobs_list[self.cursor]
            if k in (c.KEY_DOWN, c.KEY_UP):
                self.cursor = (self.cursor + (1 if k == c.KEY_DOWN else -1)) % len(
                    self.jobs_list
                )
            elif k in ("p", "P", "r", "R"):
                self.jobs.action(pause=k.lower() == "p")
            elif k == " ":
                self.jobs.action(row["id"], row["state"] in ("waiting", "active"))
            elif k in ("d", "D", c.KEY_DC):
                self.jobs.remove(row["id"])
                self.jobs_list = self.jobs.rows()
                self.cursor = max(0, min(self.cursor, len(self.jobs_list) - 1))
            elif k in ("c", "C"):
                self.jobs.clear_done()
                self.jobs_list = self.jobs.rows()
                self.cursor = 0
            elif k in ("o", "O"):
                self.open_in_file_manager(Path(row["folder"]))
            elif k in ("\n", "\r", c.KEY_ENTER) and row["state"] == "done":
                try:
                    self.details = inspect_file(
                        Path(row["folder"]) / row["name"], lang=self.lang
                    )
                except ERRORS as e:
                    self.details = [error(e)]
                self.inspect_return = "queue"
                self.panel("inspect")

    def run(self):
        self.jobs = Jobs(
            max_workers=self.cfg.get("max_workers", 1),
            max_retries=self.cfg.get("max_retries", 3),
        )
        try:
            self.jobs.start()
            self.jobs_list = self.jobs.rows()
            self.refresh()
            dirty = True
            while True:
                if self.jobs.changed.is_set():
                    self.jobs.changed.clear()
                    anchor = (
                        self.choices.get(self.cursor)
                        if self.overlay == "queue"
                        else None
                    )
                    self.jobs_list = self.jobs.rows()
                    if anchor:
                        self.cursor = next(
                            (
                                i
                                for i, r in enumerate(self.jobs_list)
                                if r["id"] == anchor
                            ),
                            0,
                        )
                    dirty = True
                if self.covers.changed.is_set():
                    self.covers.changed.clear()
                    dirty = True
                if self.anilist.changed.is_set():
                    self.anilist.changed.clear()
                    dirty = True
                if self.overlay == "library" and self.shelf_tick():
                    dirty = True
                if not self.overlay:
                    if self.quality_tick() or self.poll_usb():
                        dirty = True
                    if (
                        self.pending
                        and not self.chosen
                        and (not self.buf or self.mode == "catalog" or not self.choices)
                        and not self.pending.empty()
                    ):
                        self.receive()
                        dirty = True
                    if (
                        not self.pending
                        and not self.chosen
                        and time.monotonic() >= self.next_check
                    ):
                        self.refresh()
                        dirty = True
                if dirty:
                    draw(self, *(self.overlay_view() if self.overlay else self.view()))
                    dirty = False
                try:
                    k = self.win.get_wch()
                except c.error:
                    continue
                dirty = True
                try:
                    self.quality_after = time.monotonic() + 0.35
                    self.handle(k)
                    if self.show_queue:
                        self.show_queue = False
                        self.panel("queue")
                except ERRORS as e:
                    self.note = error(e)
        finally:
            if hasattr(self, "watch"):
                self.watch.close()
            self.jobs.close()
