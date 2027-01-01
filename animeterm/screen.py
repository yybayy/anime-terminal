"""Shared layout for the catalog, episode picker and transfer desk."""

import curses

from .core import SITES, cellwidth, clip, columns, provider, size
from .discovery import hints
from .media import episode_info


def draw(self, title, lines, unused, prompt):
    win = self.win
    h, w = win.getmaxyx()
    win.erase()
    self.hits = []
    layer = self.overlay
    catalog = not layer and self.mode == "catalog"
    episodes = not layer and self.mode == "episodes" and not self.chosen
    panel = w >= 106 and not layer and not self.chosen
    edge = w - 35 if panel else w - 2

    def put(y, x, text, c=7, b=False):
        if not 0 <= y < h or not 0 <= x < w - 1:
            return
        attr = (
            curses.color_pair(c)
            if self.colors
            else (curses.A_REVERSE if c in (3, 4, 12, 13, 19) else 0)
        )
        try:
            win.addstr(
                y, x, clip(str(text), w - x - 1), attr | (curses.A_BOLD if b else 0)
            )
        except curses.error:
            pass

    def band(y, x, width, text, c, b=False):
        txt = clip(text, width)
        put(y, x, txt + " " * (width - cellwidth(txt)), c, b)

    if h < 16 or w < 48:
        put(0, 0, "En az 48 × 16 / Resize window", 6)
        win.refresh()
        return
    self.limit = h - 12
    self.pages = max(1, (len(lines) + self.limit - 1) // self.limit)
    if self.choices and self.cursor not in self.choices:
        self.cursor = next(
            (i for i in self.choices if i >= self.page * self.limit),
            next(iter(self.choices)),
        )
    if self.cursor in self.choices:
        self.page = self.cursor // self.limit
    self.page = max(0, min(self.page, self.pages - 1))
    start = self.page * self.limit
    tr = self.lang == "tr"
    loc = lambda a, b: a if tr else b
    current = (
        self.results[self.cursor]
        if catalog and 0 <= self.cursor < len(self.results)
        else self.anime
    )
    if layer:
        headline = title
        tip = prompt
    elif self.chosen:
        headline = title
        tip = (
            loc("Hedefi seç ve Enter'a bas", "Choose a destination")
            if self.ask_target
            else loc(
                "Son kontrol   •   Enter ile kuyruğa ekle",
                "Review   •   Enter to queue",
            )
        )
    elif catalog:
        headline = title
        tip = self.t("search_ph")
    elif episodes:
        headline = title
        tip = (
            (
                loc("Seçili", "Selected")
                + f"  {len(self.marked)}  ·  "
                + size(sum(v.size for v in self.files if v.name in self.marked))
            )
            if self.marked
            else loc(
                "Tek bölüm için Enter   ·   Birkaç bölüm için Boşluk",
                "Enter for one   ·   Space to select several",
            )
        )
    else:
        headline = title
        tip = loc("Bir kaynak veya klasör seç", "Choose a source or folder")
    active = sum(r["state"] in ("active", "waiting") for r in self.jobs_list)
    usb = "USB " + str(len(self.drives)) if self.drives else self.t("usb_none")
    badge = "TR+EN" if not self.english else "EN"
    band(0, 1, w - 2, "", 14)
    put(0, 1, "  ◢ ANIME  ", 3, True)
    put(0, 13, " " + badge + " ", 19, True)

    progress = self.t("refreshing") if self.pending else self.checked
    if w >= 75:
        put(0, 22, progress, 8)
    put(0, w - 14, clip(usb, 12), 18, True)
    tag = loc("Kuyruk", "Queue") + f" {active}"
    put(0, w - 30, tag, 16, True)
    self.hits.append((0, w - 30, w - 15, curses.KEY_F11))
    if catalog:
        headline = (
            f"{self.group_count} "
            + loc("başlık", "titles")
            + f"   ·   {self.record_count} "
            + loc("kayıt", "records")
        )
        if self.group:
            headline = loc("Sürümler", "Versions") + "   /   " + self.group
    if catalog and self.only_stars:
        headline += "  ★"
    if catalog and self.hd_only:
        headline += "  1080p+"
    put(2, 2, columns(headline, f"{self.page + 1} / {self.pages}", edge - 3), 1, True)
    focus = None
    if catalog:
        band(3, 2, edge - 3, "", 10)
        tag = " " + self.t("search") + " "
        put(3, 2, tag, 13, True)
        x = 3 + cellwidth(tag)
        shown = clip(self.buf, edge - x - 3)
        if not self.buf:
            put(3, x, clip(tip, edge - x - 2), 11)
        else:
            if current and current.title.lower().startswith(self.buf.lower()):
                put(
                    3,
                    x,
                    clip(self.buf + current.title[len(self.buf) :], edge - x - 2),
                    11,
                )
            put(3, x, shown, 10, True)
        focus = (3, x + cellwidth(shown))
    else:
        band(
            3,
            2,
            edge - 3,
            "  " + (self.buf if self.buf and not layer else tip),
            10,
            True,
        )
    if catalog:
        rhs = loc("Altyazı     Kaynak     Video", "Subs        Source     Video")
        label = columns(self.t("title_col"), rhs, edge - 7)
    elif episodes:
        label = columns(
            self.t("episodes"), loc("Video    Boyut", "Video    Size"), edge - 7
        )
    else:
        label = loc("Seçenekler", "Options") if not layer else " "
        if layer == "library":
            label = columns(
                loc("Bölüm", "Episode")
                if self.open_folder
                else loc("Klasör", "Folder"),
                loc("İzleme durumu", "Progress"),
                edge - 7,
            )
    put(5, 4, label, 8, True)
    put(6, 2, "─" * (edge - 3), 5)
    for i, (text, marked) in enumerate(lines[start : start + self.limit]):
        index = start + i
        y = 7 + i
        selected = index == self.cursor and index in self.choices
        if index in self.choices:
            self.hits.append((y, 1, edge, ("row", index)))
        if selected:
            band(y, 2, edge - 3, " ▸ " + text, 4, True)
        else:
            put(
                y,
                5,
                clip(text, edge - 6),
                2 if marked else 7 if i % 2 == 0 else 20,
                marked,
            )
    if panel:
        x = edge + 2
        for y in range(2, h - 5):
            band(y, x, 31, "", 14)
        top = 3

        def info(text, c=14):
            nonlocal top
            if top < h - 5:
                put(top, x + 2, clip(text, 27), c, True)
            top += 1

        info("◆  " + self.t("details"), 18)
        if current and (not catalog or self.choices):
            pixels = self.covers.preview(current) if catalog and h >= 36 else None
            if (
                pixels
                and self.colors
                and curses.COLORS >= 256
                and curses.COLOR_PAIRS >= 248
            ):
                for row in pixels:
                    for j, color in enumerate(row):
                        pair = color + 16
                        curses.init_pair(pair, color, 235)
                        put(top, x + 7 + j, "█", pair)
                    top += 1
            info(current.title)
            if current.alt:
                info(current.alt, 8)
            info(SITES[provider(current)], 16)
            info(
                current.sub + loc(" altyazı · kaynak etiketi", " subs · source label"),
                18,
            )
            if current.state:
                info(current.state, 18)
            if current.url in self.checked_at:
                info(loc("Kontrol ", "Checked ") + self.checked_at[current.url], 8)
            if catalog:
                if current.score:
                    info("★ " + current.score + "   " + current.count, 16)
                if current.genres:
                    info(current.genres, 15)
                q = self.quality_label(current)
                info(
                    loc("Kaynak ", "Source ") + q
                    if current.url in self.quality and self.quality[current.url][0] == q
                    else loc("Etiket ", "Label ") + q,
                    8,
                )
                if (
                    current.url in self.quality
                    and self.quality[current.url][0] == "Okunamadı"
                ):
                    info(loc("Erişilemedi", "Unavailable"), 16)
                if self.groups_by_url.get(current.url):
                    info(loc("Enter → Sürümler", "Enter → Versions"), 18)
            elif episodes and self.files:
                v = self.files[self.cursor]
                info(v.name.rsplit(".", 1)[-1].upper() + "   " + size(v.size), 16)
                info(loc("Ad etiketi ", "Filename ") + hints(v.name), 15)
                ranges, gaps = episode_info(self.files)
                if ranges:
                    info(ranges, 8)
                if gaps:
                    info(loc("Eksik? ", "Gaps? ") + gaps, 16)
    put(h - 5, 2, "─" * (w - 4), 5)
    note = self.note or self.problem
    if layer:
        note = self.overlay_note
    if not note and episodes and self.files:
        note = self.files[self.cursor].name
    if not note and catalog and self.group:
        note = current.title if current else ""
    if not note and catalog and current and self.choices:
        note = (
            loc("Adını yaz veya ↑ ↓ ile seç", "Type or select with ↑ ↓")
            + "   ·   "
            + current.title
            + "   ·   "
            + SITES[provider(current)]
        )
        if current.url in self.groups_by_url:
            note = (
                loc("Enter ile sürümleri karşılaştır", "Enter to compare versions")
                + "   ·   "
                + current.title
            )
    if not note and not layer and self.mode == "sources" and self.choices:
        note = self.options[self.cursor][1]
    if not note and self.chosen and not layer and not self.ask_target:
        note = str(self.folder)
    if not note and self.chosen and not layer:
        note = loc("Esc ile geri dön", "Esc to go back")
    put(h - 4, 2, clip(note, w - 5), 6 if self.problem or self.note else 8)
    for j, row in enumerate(self.buttons()):
        x = 2
        for i, (key, desc, action) in enumerate(row):
            n = cellwidth(key) + cellwidth(desc) + 3
            if x + n > w - 2:
                break
            put(
                h - 3 + 2 * j,
                x,
                " " + key + " ",
                (19 if i == 0 else 21 if i == 1 else 12) if j == 0 else 13,
                True,
            )
            put(h - 3 + 2 * j, x + cellwidth(key) + 3, desc, 7, True)
            self.hits.append((h - 3 + 2 * j, x, x + n, action))
            x += n + 2
    try:
        curses.curs_set(1 if focus else 0)
        if focus:
            win.move(*focus)
    except curses.error:
        pass
    win.refresh()
