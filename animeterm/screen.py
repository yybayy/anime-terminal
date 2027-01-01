"""Modern rounded-box TUI layout for catalog, episodes, queue, library, and settings."""

import curses

from .core import SITES, cellwidth, clip, columns, provider, size
from .discovery import hints
from .media import episode_info

# Theme occupies color pairs 1..22. Dynamic cover half-block pairs safely use 32..250.
COVER_PAIR_MIN = 32


def _alloc_cover_pair(state, fg, bg):
    """Allocate a dynamic (fg, bg) color pair without colliding with theme pairs."""
    max_pair = min(curses.COLOR_PAIRS - 1, 250)
    if max_pair < COVER_PAIR_MIN + 8:
        return None
    cache = state.setdefault("_cover_pairs", {})
    key = (fg, bg)
    if key in cache:
        return cache[key]
    nxt = state.get("_cover_next_pair", COVER_PAIR_MIN)
    if nxt > max_pair:
        # Reset ring buffer cleanly on image change to prevent unbounded growth.
        cache.clear()
        nxt = COVER_PAIR_MIN
    try:
        curses.init_pair(nxt, fg, bg)
    except curses.error:
        return None
    cache[key] = nxt
    state["_cover_next_pair"] = nxt + 1
    return nxt


def _render_halfblock_cover(put, pixels, top, x_start, max_y, win_state):
    """Render (top_color, bottom_color) rows using Unicode upper half block ``▀``."""
    for row in pixels:
        if top >= max_y:
            break
        for j, (fg, bg) in enumerate(row):
            pair = _alloc_cover_pair(win_state, fg, bg)
            if pair is None:
                return top
            put(top, x_start + j, "▀", pair)
        top += 1
    return top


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
    list_w = edge - 1

    def style(c=7, b=False):
        if not self.colors:
            attr = curses.A_REVERSE if c in (3, 4, 12, 13, 19, 21) else 0
        else:
            attr = curses.color_pair(c)
        return attr | (curses.A_BOLD if b else 0)

    def put(y, x, text, c=7, b=False):
        if not 0 <= y < h or not 0 <= x < w - 1:
            return
        try:
            win.addstr(y, x, clip(str(text), w - x - 1), style(c, b))
        except curses.error:
            pass

    def band(y, x, width, text, c, b=False):
        if width < 1:
            return
        txt = clip(text, width)
        put(y, x, txt + " " * max(0, width - cellwidth(txt)), c, b)

    def box(y, x, bh, bw, label="", color=5):
        if bh < 2 or bw < 2 or y < 0 or x < 0 or y + bh > h or x + bw > w:
            return
        put(y, x, "╭" + ("─" * (bw - 2)) + "╮", color)
        if label and bw > cellwidth(label) + 4:
            put(y, x + 2, " " + label + " ", 1, True)
        for ry in range(y + 1, y + bh - 1):
            put(ry, x, "│", color)
            put(ry, x + bw - 1, "│", color)
        put(y + bh - 1, x, "╰" + ("─" * (bw - 2)) + "╯", color)

    if h < 16 or w < 48:
        put(0, 0, "En az 48 × 16 / Resize window", 6)
        win.refresh()
        return

    # Layout heights: top bar (3) + search/status box (3) + list box (h-10) + bottom bar (4)
    list_h = max(4, h - 10)
    self.limit = max(1, list_h - 4)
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

    current = (
        self.results[self.cursor]
        if catalog and 0 <= self.cursor < len(self.results)
        else self.anime
    )

    # Top rounded header bar (y = 0..2)
    box(0, 1, 3, w - 2, "", 5)
    put(1, 3, "anime-terminal", 15, True)
    sub_filter = getattr(self, "sub_filter", "all")
    if sub_filter == "all" and self.english:
        sub_filter = "en"
    badge_key = {"tr": "subs_tr", "en": "subs_en", "dub": "subs_dub"}.get(
        sub_filter, "subs_all"
    )
    badge = self.t(badge_key)
    bx = 19
    put(1, bx, f"[{badge}]", 19, True)
    bx += cellwidth(badge) + 3
    sort_mode = getattr(self, "sort_mode", "default")
    if catalog and sort_mode != "default" and w >= 88:
        slabel = self.t("sort_" + sort_mode)
        put(1, bx, slabel, 16, True)
        bx += cellwidth(slabel) + 2
    progress = self.t("refreshing") if self.pending else self.checked
    if w >= 92 and progress:
        put(1, bx, progress, 8)
    active = sum(r["state"] in ("active", "waiting") for r in self.jobs_list)
    usb = (
        self.usb_error
        or (f"USB {len(self.drives)}" if self.drives else self.t("usb_none"))
    )
    usb_txt = clip(usb, 18)
    ux = max(2, w - 3 - cellwidth(usb_txt))
    put(1, ux, usb_txt, 18 if self.drives else 8, bool(self.drives))
    qtag = f"{self.t('queue')} {active}"
    qx = ux - cellwidth(qtag) - 3
    if qx > bx:
        put(1, qx, qtag, 16, True)
        self.hits.append((1, qx, qx + cellwidth(qtag) + 1, curses.KEY_F11))

    # Headline & contextual tip
    if layer:
        headline = title
        tip = prompt
    elif self.chosen:
        headline = title
        tip = (
            self.t("choose_dest") if self.ask_target else self.t("review_queue")
        )
    elif catalog:
        headline = (
            f"{self.group_count} {self.t('titles')} · {self.record_count} {self.t('records')}"
        )
        if self.group:
            headline = f"{self.t('versions')} / {self.group}"
        if self.only_stars:
            headline += " ★"
        if self.hd_only:
            headline += " 1080p+"
        tip = self.t("search_ph")
    elif episodes:
        headline = title
        tip = (
            f"{self.t('selected')} {len(self.marked)} · "
            f"{size(sum(v.size for v in self.files if v.name in self.marked))}"
            if self.marked
            else self.t("ep_tip")
        )
    else:
        headline = title
        tip = self.t("choose_source")

    # Search / Status rounded box (y = 3..5)
    note = self.note or self.problem
    if layer:
        note = self.overlay_note
    box_label = self.t("search") if catalog else self.t("status")
    box(3, 1, 3, list_w, box_label, 5)
    focus = None
    inner_top_w = list_w - 4
    if catalog:
        shown = clip(self.buf, max(1, inner_top_w - 2))
        if not self.buf:
            put(4, 3, clip(tip, inner_top_w), 11)
        else:
            if current and current.title.lower().startswith(self.buf.lower()):
                put(
                    4,
                    3,
                    clip(self.buf + current.title[len(self.buf) :], inner_top_w),
                    11,
                )
            put(4, 3, shown, 7, True)
        focus = (4, 3 + cellwidth(shown))
        # Display transient notification right-aligned inside Search box (never hides bottom bar)
        if note and inner_top_w > cellwidth(shown) + 14:
            max_note = inner_top_w - cellwidth(shown) - 3
            ntxt = clip(note, max_note)
            put(4, list_w - 2 - cellwidth(ntxt), ntxt, 6, True)
    else:
        msg = self.buf if self.buf and not layer else (note or tip)
        put(4, 3, clip(msg, inner_top_w), 6 if (note and not self.buf and not layer) else 7, True)

    # List rounded box (y = 6..6+list_h-1)
    box(6, 1, list_h, list_w, "", 5)
    inner_w = list_w - 4
    hdr_left = headline
    page_str = f"{self.page + 1}/{self.pages}"
    if catalog:
        rhs = f"{self.t('subs_col'):<9} {self.t('source_col'):<7} {self.t('video_col'):>7}"
        col_hdr = columns(f"{self.t('title_col')}  ({page_str})", rhs, inner_w)
    elif episodes:
        col_hdr = columns(
            f"{self.t('episodes')}  ({page_str})",
            f"{self.t('video_col')}   {self.t('size_col')}",
            inner_w,
        )
    elif layer == "library":
        col_hdr = columns(
            f"{self.t('episode') if self.open_folder else self.t('folder')}  ({page_str})",
            self.t("progress_col"),
            inner_w,
        )
    else:
        col_hdr = columns(hdr_left, page_str, inner_w)
    put(7, 3, clip(col_hdr, inner_w), 8, True)
    put(8, 2, "─" * (list_w - 2), 5)

    for i, (text, marked) in enumerate(lines[start : start + self.limit]):
        index = start + i
        y = 9 + i
        if y >= 6 + list_h - 1:
            break
        selected = index == self.cursor and index in self.choices
        if index in self.choices:
            self.hits.append((y, 2, list_w, ("row", index)))
        if selected:
            band(y, 2, list_w - 2, "▸ " + text, 4, True)
        else:
            put(
                y,
                3,
                clip(text, inner_w),
                2 if marked else 7 if i % 2 == 0 else 20,
                marked,
            )

    # Right Details rounded card (y = 3..h-5)
    if panel:
        px = edge + 1
        pw = w - px - 1
        ph = h - 7
        box(3, px, ph, pw, self.t("details"), 5)
        top = 5
        max_y = 3 + ph - 1
        dwidth = pw - 4

        def info(text, c=7, b=False):
            nonlocal top
            if top < max_y:
                put(top, px + 2, clip(text, dwidth), c, b)
            top += 1

        def kv(k, v, vc=7):
            nonlocal top
            if top < max_y:
                put(top, px + 2, clip(k, 10).ljust(10), 8)
                put(top, px + 12, clip(v, max(1, dwidth - 10)), vc)
            top += 1

        if current and (not catalog or self.choices):
            # Half-block 2x vertical resolution cover preview when space allows
            pixels = (
                self.covers.preview(current)
                if catalog and h >= 32 and pw >= 28
                else None
            )
            if pixels and self.colors and curses.COLORS >= 256:
                state = self.__dict__
                cx = px + max(2, (pw - len(pixels[0])) // 2)
                top = _render_halfblock_cover(put, pixels, top, cx, max_y - 4, state)
                top += 1

            info(current.title, 7, True)
            if current.alt:
                info(current.alt, 8)
            top += 1
            kv(self.t("source_col"), SITES[provider(current)], 16)
            kv(self.t("subs_col"), f"{current.sub} · {self.t('source_label')}", 18)
            if current.state:
                kv(self.t("state"), current.state, 18)
            if current.url in self.checked_at:
                kv(self.t("checked").strip(), self.checked_at[current.url], 8)
            if catalog:
                if current.score:
                    kv(self.t("score"), current.score, 16)
                if current.count:
                    kv(self.t("episodes"), current.count, 7)
                if current.genres:
                    kv(self.t("type"), current.genres, 15)
                q = self.quality_label(current)
                qlbl = (
                    self.t("source_prefix").strip()
                    if current.url in self.quality and self.quality[current.url][0] == q
                    else self.t("label_prefix").strip()
                )
                kv(qlbl, q, 18 if "1080" in q or "2160" in q else 8)
                # Optional AniList enriched metadata
                anilist = getattr(self, "anilist", None)
                meta = anilist.get_cached(current.title) if anilist else None
                if meta:
                    top += 1
                    info(self.t("anilist_lbl"), 15, True)
                    if meta.get("score"):
                        kv(self.t("score"), meta["score"], 16)
                    if meta.get("genres"):
                        info(", ".join(meta["genres"][:3]), 8)
                if (
                    current.url in self.quality
                    and self.quality[current.url][0] == "Okunamadı"
                ):
                    info(self.t("unavailable"), 6)
                if self.groups_by_url.get(current.url):
                    info(self.t("enter_versions"), 18, True)
            elif episodes and self.files:
                v = self.files[self.cursor]
                kv(self.t("video_col"), f"{v.name.rsplit('.', 1)[-1].upper()} · {size(v.size)}", 16)
                kv(self.t("filename_prefix").strip(), hints(v.name), 15)
                ranges, gaps = episode_info(self.files)
                if ranges:
                    kv(self.t("episodes"), ranges, 8)
                if gaps:
                    kv(self.t("gaps_prefix").strip(), gaps, 16)

    # Bottom rounded shortcut bar (y = h-4..h-1, 2 rows — ALWAYS visible, never hidden by note!)
    box(h - 4, 1, 4, w - 2, "", 5)
    for j, row in enumerate(self.shortcuts_rows() if hasattr(self, "shortcuts_rows") else self.buttons()):
        x = 3
        y = h - 3 + j
        for i, (key, desc, action) in enumerate(row):
            n = cellwidth(key) + cellwidth(desc) + 2
            if x + n > w - 2:
                break
            if i > 0:
                put(y, x, "│", 5)
                x += 2
            kc = 19 if (j == 0 and i == 0) else (21 if (j == 0 and i == 1) else (15 if j == 0 else 18))
            put(y, x, key, kc, True)
            put(y, x + cellwidth(key) + 1, desc, 8)
            self.hits.append((y, x, x + n + 1, action))
            x += n + 2

    try:
        curses.curs_set(1 if focus else 0)
        if focus:
            win.move(*focus)
    except curses.error:
        pass
    win.refresh()
