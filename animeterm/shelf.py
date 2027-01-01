import curses as c
import queue
import shutil
import threading

from .core import ERRORS, clean, columns, error, size
from .media import episode_number, inspect_file
from .player import library, play
from .subtitles import attach_folder_subs, fetch_online_tr_subs
from .watch import Watch, clock


class Shelf:
    def open_library(self):
        self.panel("library")
        if not hasattr(self, "watch"):
            self.watch = Watch()
        self.shelf = {}
        self.shelf_items = []
        self.shelf_queue = None
        self.open_folder = None
        self.confirm_delete = None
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

    def preferred(self):
        if self.open_folder:
            return self.watch.summary(self.shelf[self.open_folder])[0]
        latest = max(
            self.shelf,
            key=lambda folder: max(self.watch.get(p).order for p in self.shelf[folder]),
            default=None,
        )
        return list(self.shelf).index(latest) if latest else 0

    def shelf_tick(self):
        changed = self.watch.refresh()
        if changed and self.open_folder and self.player is not None:
            # Follow autoplay unless the user is browsing a different selection.
            if self.shelf_items and 0 <= self.cursor < len(self.shelf_items):
                selected = self.shelf[self.open_folder][self.cursor]
                if selected == getattr(self, "playing_path", None):
                    self.cursor = self.preferred()
                    self.playing_path = self.shelf[self.open_folder][self.cursor]

        if self.shelf_queue and not self.shelf_queue.empty():
            self.shelf, self.overlay_note = self.shelf_queue.get()
            self.shelf_queue = None
            if self.open_folder not in self.shelf:
                self.open_folder = None
            self.cursor = self.preferred()
            self.page = self.cursor // self.limit
            return True
        if self.player is not None and self.player.poll() is not None:
            self.overlay_note = (
                self.t("mpv_failed_err") if self.player.returncode else ""
            )
            self.player = None
            return True
        return changed

    def shelf_view(self):
        self.shelf_tick()
        self.shelf_items = list(
            self.shelf[self.open_folder] if self.open_folder else self.shelf
        )
        width = self.win.getmaxyx()[1] - 8
        title = self.t("library")
        tip = self.t("lib_hint")
        if self.open_folder:
            videos = self.shelf[self.open_folder]
            _, count = self.watch.summary(videos)
            title = f"✓ {count}/{len(videos)} / " + clean(self.open_folder.name)
            idx = max(0, min(self.cursor, len(videos) - 1)) if videos else 0
            state = self.watch.get(videos[idx]) if videos else None
            if state and state.pos:
                tip = f"{self.t('resume')} {clock(state.pos)}"
            elif state and state.done:
                tip = self.t("replay")
            else:
                tip = self.t("play")
            tip += (
                f" · {self.t('autoplay')} · "
                + ("Anime4K F2/F3" if self.enhance else "mpv")
            )
        lines = []
        height = self.win.getmaxyx()[0]
        limit = max(1, height - 14)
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
                progress = self.watch.get(path)
                marker = "✓" if progress.done else "▶" if progress.pos else "·"
                if progress.pos:
                    right = clock(progress.pos) + (
                        " / " + clock(progress.duration) if progress.duration else ""
                    )
                elif progress.done:
                    right = self.t("watched")
            else:
                videos = self.shelf[path]
                index, count = self.watch.summary(videos)
                progress = self.watch.get(videos[index])
                right = f"✓ {count}/{len(videos)}"
                if count == len(videos) and not progress.pos:
                    right = f"{self.t('done')}   {right}"
                elif progress.order or count:
                    episode = episode_number(videos[index].name)
                    label = f"{self.t('video_word')} {index + 1}"
                    if episode:
                        season, num = episode
                        label = (
                            (f"S{season} " if season else "")
                            + f"{self.t('ep_short')} {num}"
                        )
                    right = (
                        label
                        + ("  " + clock(progress.pos) if progress.pos else "")
                        + "   "
                        + right
                    )
                marker = "▸"
            lines.append(
                (
                    columns(
                        f"{i + 1:3}  {marker}  " + clean(path.name or str(path)),
                        right,
                        width,
                    ),
                    bool(self.open_folder and progress.done),
                )
            )
        if not lines:
            message = self.t("scanning") if self.shelf_queue else self.t("no_videos")
            lines = [(message, True), (clean(self.root), False)]
        else:
            self.cursor = max(0, min(self.cursor, len(lines) - 1))
            if getattr(self, "confirm_delete", None) is not None:
                self.overlay_note = self.t(
                    "confirm_del", name=self.confirm_delete.name
                )
            elif not self.overlay_note or self.overlay_note == getattr(
                self, "shelf_hint", None
            ):
                self.shelf_hint = clean(self.shelf_items[self.cursor])
                self.overlay_note = self.shelf_hint
        return title, lines, "", tip

    def shelf_key(self, k):
        confirm = getattr(self, "confirm_delete", None)
        if confirm is not None:
            self.confirm_delete = None
            if k in ("x", "X", "y", "Y", "\n", "\r", c.KEY_ENTER):
                try:
                    if not confirm.is_symlink():
                        if confirm.is_dir():
                            shutil.rmtree(confirm)
                        elif confirm.is_file():
                            confirm.unlink()
                    self.overlay_note = self.t("deleted", name=confirm.name)
                    if self.open_folder == confirm:
                        self.open_folder = None
                    self.load_library()
                except ERRORS as exc:
                    self.overlay_note = error(exc)
            else:
                self.overlay_note = ""
            return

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
            elif k in ("o", "O"):
                path = self.shelf_items[self.cursor]
                target = path if path.is_dir() else path.parent
                self.open_in_file_manager(target)
            elif k in ("x", "X"):
                self.confirm_delete = self.shelf_items[self.cursor]
                self.overlay_note = self.t(
                    "confirm_del", name=self.confirm_delete.name
                )
            elif k in ("i", "I") and self.open_folder:
                path = self.shelf_items[self.cursor]
                try:
                    self.details = inspect_file(path, lang=self.lang)
                except ERRORS as exc:
                    self.details = [error(exc)]
                self.inspect_return = "library"
                self.panel("inspect")
            elif k in ("m", "M") and self.open_folder:
                path = self.shelf_items[self.cursor]
                cur = self.watch.get(path)
                self.watch.set_done(path, not cur.done)
            elif k in ("r", "R") and self.open_folder:
                path = self.shelf_items[self.cursor]
                self.watch.reset(path)
            elif k in ("s", "S"):
                folder = (
                    self.open_folder
                    if self.open_folder
                    else self.shelf_items[self.cursor]
                )
                try:
                    attached = attach_folder_subs(folder, lang_tag="tr")
                    if attached:
                        self.overlay_note = self.t(
                            "subs_attached", count=len(attached)
                        )
                    else:
                        dl, online_att = fetch_online_tr_subs(
                            folder.name, folder, lang_tag="tr"
                        )
                        self.overlay_note = (
                            self.t("subs_fetched", dl=len(dl), att=len(online_att))
                            if dl or online_att
                            else self.t("subs_none")
                        )
                except ERRORS as exc:
                    self.overlay_note = error(exc)
            elif k in ("\n", "\r", c.KEY_ENTER):
                path = self.shelf_items[self.cursor]
                if not self.open_folder:
                    self.open_folder = path
                    self.cursor = self.preferred()
                    self.page = self.cursor // self.limit
                else:
                    try:
                        if self.player and self.player.poll() is None:
                            self.overlay_note = self.t("mpv_open_err")
                            return
                        self.player = play(
                            path,
                            self.enhance,
                            following=self.shelf_items[self.cursor + 1 :],
                            watch=self.watch,
                        )
                        self.playing_path = path
                        self.overlay_note = ""
                    except ERRORS as exc:
                        self.overlay_note = error(exc)
