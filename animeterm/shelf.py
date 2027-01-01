import curses as c
import queue
import threading

from .core import ERRORS, clean, columns, error, size
from .player import library, play


class Shelf:
    def open_library(self):
        self.panel("library")
        self.shelf = {}
        self.shelf_items = []
        self.shelf_queue = None
        self.open_folder = None
        self.load_library()

    def load_library(self):
        self.shelf_queue = queue.Queue()

        def scan(q, history):
            try:
                q.put((library(self.root, history), ""))
            except ERRORS as e:
                q.put(({}, error(e)))

        threading.Thread(
            target=scan, args=(self.shelf_queue, self.jobs_list), daemon=True
        ).start()

    def shelf_tick(self):
        if self.shelf_queue and not self.shelf_queue.empty():
            self.shelf, self.overlay_note = self.shelf_queue.get()
            self.shelf_queue = None
            if self.open_folder not in self.shelf:
                self.open_folder = None
            self.cursor = self.page = 0
            return True
        if self.player is not None and self.player.poll() is not None:
            self.overlay_note = (
                "mpv oynatamadı. V ile normal profili dene."
                if self.player.returncode
                else ""
            )
            self.player = None
            return True
        return False

    def shelf_view(self):
        tr = self.lang == "tr"
        self.shelf_tick()
        self.shelf_items = list(
            self.shelf[self.open_folder] if self.open_folder else self.shelf
        )
        width = self.win.getmaxyx()[1] - 8
        title = "Kitaplık" if tr else "Library"
        tip = (
            "Klasör seç  •  Enter ile bölümleri gör"
            if tr
            else "Select a folder  •  Enter to view episodes"
        )
        if self.open_folder:
            title += "   /   " + clean(self.open_folder.name)
            tip = "Enter  ▶  mpv    •    " + (
                ("Anime4K   F2 aç / F3 kapat" if tr else "Anime4K   F2 on / F3 off")
                if self.enhance
                else ("Sistem profili" if tr else "System profile")
            )
        lines = []
        height = self.win.getmaxyx()[0]
        limit = max(1, height - 12)
        for i, path in enumerate(self.shelf_items):
            self.choices[i] = str(i)
            if i // limit != max(self.cursor, 0) // limit:
                lines.append(("", False))
                continue
            if self.open_folder:
                try:
                    right = size(path.stat().st_size)
                except OSError:
                    right = "?"
                marker = "▶"
            else:
                right = f"{len(self.shelf[path])} video"
                marker = "▸"
            lines.append(
                (
                    columns(
                        f"{i + 1:3}  {marker}  " + clean(path.name or str(path)),
                        right,
                        width,
                    ),
                    False,
                )
            )
        if not lines:
            message = (
                ("Klasörler taranıyor…" if tr else "Scanning…")
                if self.shelf_queue
                else (
                    "Video yok. USB bağla ve F5 ile yenile."
                    if tr
                    else "No videos. Connect a drive and press F5."
                )
            )
            lines = [(message, True), (clean(self.root), False)]
        else:
            self.cursor = max(0, min(self.cursor, len(lines) - 1))
            if not self.overlay_note or self.overlay_note == getattr(
                self, "shelf_hint", None
            ):
                self.shelf_hint = clean(self.shelf_items[self.cursor])
                self.overlay_note = self.shelf_hint
        return title, lines, "", tip

    def shelf_key(self, k):
        self.overlay_note = ""
        if k == "\x1b" and self.open_folder:
            self.cursor = list(self.shelf).index(self.open_folder)
            self.page = self.cursor // self.limit
            self.open_folder = None
        elif k == "\x1b":
            self.panel("")
        elif k == c.KEY_F5:
            self.load_library()
        elif k in ("v", "V"):
            self.enhance = not self.enhance
        elif self.shelf_items:
            if k in (
                c.KEY_UP,
                c.KEY_DOWN,
                c.KEY_LEFT,
                c.KEY_RIGHT,
                c.KEY_PPAGE,
                c.KEY_NPAGE,
            ):
                delta = 1 if k in (c.KEY_DOWN, c.KEY_RIGHT, c.KEY_NPAGE) else -1
                self.cursor = (
                    self.cursor
                    + delta * (1 if k in (c.KEY_UP, c.KEY_DOWN) else self.limit)
                ) % len(self.shelf_items)
            elif k in ("\n", "\r", c.KEY_ENTER):
                path = self.shelf_items[self.cursor]
                if not self.open_folder:
                    self.open_folder = path
                    self.cursor = self.page = 0
                else:
                    try:
                        if self.player and self.player.poll() is None:
                            self.overlay_note = "mpv açık. Önce mevcut videoyu kapat."
                            return
                        self.player = play(path, self.enhance)
                        self.overlay_note = "▶  " + clean(path.name)
                    except ERRORS as exc:
                        self.overlay_note = error(exc)
