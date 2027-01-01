import curses as c
import queue
import time
from pathlib import Path

from .core import ERRORS, columns, error
from .discovery import Covers, groups, series
from .jobs import Jobs
from .media import inspect_file
from .screen import draw
from .shelf import Shelf


class Desk(Shelf):
    def setup(self):
        self.jobs_list = []
        self.overlay = self.overlay_note = self.group = ""
        self.groups_by_url = {}
        self.group_count = self.record_count = 0
        self.covers = Covers()
        self.checked_at = {}
        self.scans = queue.Queue()
        self.scanning = False
        self.pages = 1
        self.show_queue = False
        self.player = None
        self.enhance = True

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
        self.note = f"{count} dosya kuyruğa eklendi."
        self.show_queue = True

    def panel(self, name):
        if self.overlay:
            self.page, self.cursor, self.buf, self.choices = self.return_to
        self.overlay = name
        self.overlay_note = ""
        if name:
            self.return_to = self.page, self.cursor, self.buf, self.choices
            self.page, self.cursor, self.buf, self.choices = 0, -1, "", {}

    def buttons(self):
        def L(a, b):
            words = {"Aç": "open", "Tamamla": "complete", "Hedef seç": "pick_target"}
            if self.lang not in ("tr", "en") and a in words:
                return self.t(words[a])
            return a if self.lang == "tr" else b

        enter = lambda s: ("Enter", s, "\n")
        back = ("Esc", self.t("back"), "\x1b")
        helpkey = ("F1", L("Yardım", "Help"), c.KEY_F1)
        quitkey = ("F10", self.t("quit"), c.KEY_F10)
        jobs = ("F11", L("Kuyruk", "Queue"), c.KEY_F11)
        move = ("↓", self.t("nav"), c.KEY_DOWN)
        page = ("→", self.t("page"), c.KEY_RIGHT)
        other = [jobs, helpkey, quitkey]
        if self.overlay == "library":
            first = [move, back]
            if self.shelf_items:
                first.insert(
                    0,
                    enter(
                        L("Oynat", "Play")
                        if self.open_folder
                        else L("Klasörü aç", "Open folder")
                    ),
                )
            if self.open_folder:
                if self.shelf_items:
                    progress = self.watch.get(self.shelf_items[self.cursor])
                    if progress.pos:
                        first[0] = enter(L("Devam et", "Resume"))
                    elif progress.done:
                        first[0] = enter(L("Tekrar izle", "Replay"))
                first.insert(1, ("V", L("Profil", "Profile"), "v"))
            return [
                first,
                [("F5", self.t("refresh"), c.KEY_F5), jobs, helpkey, quitkey],
            ]
        if self.overlay == "queue":
            if not self.jobs_list:
                return [[back, helpkey, quitkey]]
            st = self.jobs_list[self.cursor]["state"]
            act = (
                enter(L("İncele", "Inspect"))
                if st == "done"
                else (
                    "Space",
                    L("Duraklat", "Pause")
                    if st in ("waiting", "active")
                    else L("Devam et", "Resume"),
                    " ",
                )
            )
            return [
                [act, move, back],
                [
                    ("P", L("Tümünü duraklat", "Pause all"), "p"),
                    ("R", L("Tümünü sürdür", "Resume all"), "r"),
                    quitkey,
                ],
            ]
        if self.overlay:
            return [[back, page, jobs, quitkey]]
        if self.chosen:
            return [
                [
                    enter(
                        L("Seç", "Select")
                        if self.ask_target
                        else L("Kuyruğa ekle", "Queue")
                    ),
                    back,
                ],
                [move if self.ask_target else page, helpkey, quitkey],
            ]
        if self.mode == "catalog":
            first = [
                enter(L("Aç", "Open")),
                move,
                ("Tab", L("Tamamla", "Complete"), "\t"),
                back,
                page,
            ]
            if not self.choices:
                first = [back, ("F5", self.t("refresh"), c.KEY_F5)]
            return [
                first,
                [
                    ("F6", L("Kitaplık", "Library"), c.KEY_F6),
                    ("F4", "1080p+", c.KEY_F4),
                    jobs,
                    helpkey,
                    quitkey,
                    ("F7", self.t("lang"), c.KEY_F7),
                ],
            ]
        if not self.choices:
            return [[back, ("F5", self.t("refresh"), c.KEY_F5)], other]
        if self.mode == "sources":
            return [[enter(L("Aç", "Open")), move, back], other]
        return [
            [
                enter(L("Hedef seç", "Destination")),
                ("Space", L("İşaretle", "Mark"), " "),
                ("A", L("Klasörü seç", "Select folder"), "a"),
                back,
            ],
            [("F2", L("Kaynak", "Source"), c.KEY_F2), *other],
        ]

    def overlay_view(self):
        self.choices = {}
        tr = self.lang == "tr"
        if self.overlay == "library":
            return self.shelf_view()
        if self.overlay == "help":
            lines = (
                [
                    "Adı yaz → Tab ile tamamla → Enter ile aç. Fareyle satırı seç.",
                    "↑ ↓  Seç    ← →  Sayfa    Esc  Temizle / geri    F10  Çık",
                    "F3  Yeniler    F4  1080p+ etiketi    F5  Şimdi yenile",
                    "F6  Kitaplık    F7  Dil    F8  ★ ekle/kaldır    F9  Favoriler",
                    "Kitaplık   ✓ İzlendi    ▶ Devam et    Enter  Oynat",
                    "F2  Kaynak değiştir    Boşluk  Bölüm işaretle    A  Açık klasör",
                    "Enter  Hedef seç → Bilgisayar / USB → Enter ile onayla",
                    "F11 veya Ctrl+D  Kuyruk    Boşluk  Duraklat / yeniden dene",
                    "P  Hepsini duraklat    R  Sürdür    Enter  Biten dosyayı incele",
                    "Komutlar   indir 3 | indir 1,4-6 | indir hepsi | kaynak",
                    "liste | yeni | geri | yenile | q     Ctrl+U  Yazıyı temizle",
                    "?  Bilinmiyor. Kalite ve dil etiketleri ölçüm değildir.",
                    "TR  2 dk   EN  6 saat   •   Yalnızca izinli içerik indir.",
                ]
                if tr
                else [
                    "Type a title → Tab completes → Enter opens. Click to select.",
                    "↑ ↓ Select   ← → Page   Esc Clear / back   F10 Exit",
                    "F3 New   F4 1080p+ label   F5 Refresh   F6 Library",
                    "F7 Language   F8 Toggle star   F9 Favorites   F2 Sources",
                    "Library   ✓ Watched    ▶ Resume    Enter Play",
                    "Space Mark   A Current folder   Enter Destination → Confirm",
                    "F11 / Ctrl+D Queue   Space Pause / retry   P Pause all   R Resume",
                    "Enter Inspect completed file   Ctrl+U Clear input",
                    "indir 3 | indir 1,4-6 | indir hepsi | kaynak | liste | yeni | geri | yenile | q",
                    "? Unknown. Quality and subtitle labels are estimates.",
                    "Only download content you are authorized to save.",
                ]
            )
            self.overlay_note = ""
            return (
                ("Yardım" if tr else "Help"),
                [(t, False) for t in lines],
                "",
                "Esc  →  " + self.t("back"),
            )
        if self.overlay == "inspect":
            return (
                "TV  /  FFprobe",
                [(s, False) for s in self.details],
                "",
                "Esc  →  " + ("Kuyruk" if tr else "Queue"),
            )
        self.width = self.win.getmaxyx()[1] - 8
        lines = []
        states = dict(
            active="İniyor",
            waiting="Bekliyor",
            paused="Durdu",
            failed="Hata",
            done="Bitti",
        )
        for i, r in enumerate(self.jobs_list):
            st = r["state"]
            self.choices[i] = r["id"]
            lines.append(
                (
                    columns(
                        (states[st] if tr else st).ljust(10) + r["name"],
                        self.jobs.progress.get(
                            r["id"], r["detail"] if st == "done" else ""
                        ),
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
            lines = [
                (
                    "Henüz dosya yok. Esc ile kataloğa dön."
                    if tr
                    else "Empty. Esc to return.",
                    False,
                )
            ]
        return (
            ("Kuyruk ve geçmiş" if tr else "Queue and history"),
            lines,
            "",
            (
                "Esc ile aramaya dön   •   İndirme arka planda sürer"
                if tr
                else "Esc to browse while downloading"
            ),
        )

    def overlay_key(self, k):
        if self.overlay == "library":
            return self.shelf_key(k)
        if k == "\x1b":
            self.panel("queue" if self.overlay == "inspect" else "")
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
            elif k in ("\n", "\r", c.KEY_ENTER) and row["state"] == "done":
                try:
                    self.details = inspect_file(Path(row["folder"]) / row["name"])
                except ERRORS as e:
                    self.details = [error(e)]
                self.panel("inspect")

    def run(self):
        self.jobs = Jobs()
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
            self.jobs.close()
