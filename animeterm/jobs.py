"""Local SQLite download queue with configurable workers and retry backoff.

No media bytes live in the database.
"""

import json
import os
import re
import sqlite3
import threading
import time
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

import requests

from .core import STATE_DIR, Video, error, filename, size
from .storage import Stick, check_space, current_drive, destination
from .transfer import download

STATE = STATE_DIR


class Interrupted(Exception):
    pass


def _parse_pct(text):
    m = re.search(r"%\s*(\d+(?:\.\d+)?)", text or "")
    if m:
        return max(0.0, min(100.0, float(m.group(1))))
    return None


class Jobs:
    def __init__(self, directory=STATE, max_workers=1, max_retries=0, retry_delay=1.5):
        directory = Path(directory)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = directory / "queue.sqlite3"
        self.lock = (directory / "worker.lock").open("a+b")
        try:
            if os.name == "nt":
                import msvcrt

                self.lock.seek(0)
                msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.lock.close()
            raise ValueError("anime zaten açık. Kuyruğu açık pencereden yönet.")
        self.stop = threading.Event()
        self.wake = threading.Event()
        self._claim_lock = threading.Lock()
        self.workers = []
        self.worker = None
        self.max_workers = max(1, min(3, int(max_workers)))
        self.max_retries = max(0, min(5, int(max_retries)))
        self.retry_delay = max(0.0, float(retry_delay))
        self.progress = {}
        self.progress_pct = {}
        self.changed = threading.Event()
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs(
                id INTEGER PRIMARY KEY, name TEXT, folder TEXT, video TEXT, drive TEXT,
                state TEXT, detail TEXT, updated INTEGER, UNIQUE(folder,name))""")
            db.execute(
                "UPDATE jobs SET state='paused' WHERE state IN ('active','waiting')"
            )
        if os.name != "nt":
            self.path.chmod(0o600)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=8)
        db.row_factory = sqlite3.Row
        return db

    def configure(self, max_workers=None, max_retries=None):
        if max_retries is not None:
            self.max_retries = max(0, min(5, int(max_retries)))
        if max_workers is not None:
            self.max_workers = max(1, min(3, int(max_workers)))
            if self.workers and not self.stop.is_set():
                self._ensure_workers()
                self.wake.set()

    def _ensure_workers(self):
        self.workers = [t for t in self.workers if t.is_alive()]
        while len(self.workers) < self.max_workers:
            t = threading.Thread(
                target=self.run, args=(len(self.workers),), daemon=True
            )
            t.start()
            self.workers.append(t)
        self.worker = self.workers[0] if self.workers else None

    def start(self):
        self._ensure_workers()

    def close(self):
        self.stop.set()
        self.wake.set()
        for t in list(self.workers):
            t.join(2)
        if not any(t.is_alive() for t in self.workers):
            self.lock.close()

    def submit(self, folder, videos, drive=None):
        folder = Path(folder).absolute()
        check_space(folder, videos, drive)
        count = 0
        with closing(self.connect()) as db, db:
            for v in videos:
                name = filename(v.name)
                row = db.execute(
                    "SELECT * FROM jobs WHERE folder=? AND name=?", (str(folder), name)
                ).fetchone()
                previous = json.loads(row["video"]) if row else {}
                same_content = v.checksum and previous.get("checksum") == v.checksum
                if (
                    row
                    and not same_content
                    and previous["url"] != v.url
                    and (
                        (folder / name).exists()
                        or (folder / (name + ".part")).exists()
                        or row["state"] in ("active", "waiting")
                    )
                ):
                    raise ValueError(
                        "Aynı hedefte farklı kaynak var. Başka bir klasör seç."
                    )
                if row and row["state"] in ("active", "waiting"):
                    continue
                if (
                    row
                    and row["state"] == "done"
                    and (folder / name).is_file()
                    and v.size
                    and (folder / name).stat().st_size == v.size
                ):
                    continue
                db.execute(
                    """INSERT INTO jobs(name,folder,video,drive,state,detail,updated)
                    VALUES(?,?,?,?,'waiting','',?)
                    ON CONFLICT(folder,name) DO UPDATE SET video=excluded.video,drive=excluded.drive,
                    state='waiting',detail='',updated=excluded.updated""",
                    (
                        name,
                        str(folder),
                        json.dumps(asdict(v)),
                        json.dumps(asdict(drive)) if drive else None,
                        int(time.time()),
                    ),
                )
                count += 1
        self.wake.set()
        self.changed.set()
        return count

    def rows(self):
        with closing(self.connect()) as db:
            return db.execute("SELECT * FROM jobs ORDER BY state='done',id").fetchall()

    def action(self, ident=None, pause=False):
        states = "('active','waiting')" if pause else "('paused','failed')"
        with closing(self.connect()) as db, db:
            db.execute(
                f"UPDATE jobs SET state=?,detail='' WHERE state IN {states} AND (? IS NULL OR id=?)",
                ("paused" if pause else "waiting", ident, ident),
            )
        self.changed.set()
        self.wake.set()

    def remove(self, ident):
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM jobs WHERE id=?", (ident,))
        self.progress.pop(ident, None)
        self.progress_pct.pop(ident, None)
        self.changed.set()
        self.wake.set()

    def clear_done(self):
        with closing(self.connect()) as db, db:
            cur = db.execute("DELETE FROM jobs WHERE state='done'")
            removed = cur.rowcount
        self.changed.set()
        return removed

    def _claim_next(self, db):
        with self._claim_lock:
            with db:
                row = db.execute(
                    "SELECT * FROM jobs WHERE state='waiting' ORDER BY id LIMIT 1"
                ).fetchone()
                if not row:
                    return None
                updated = db.execute(
                    "UPDATE jobs SET state='active' WHERE id=? AND state='waiting'",
                    (row["id"],),
                ).rowcount
                return row if updated else None

    def run(self, slot=0):
        with closing(self.connect()) as db:
            while not self.stop.is_set():
                if slot >= self.max_workers:
                    break
                self.wake.clear()
                row = self._claim_next(db)
                if not row:
                    self.wake.wait(1)
                    continue
                ident = row["id"]
                self.progress[ident] = "Bağlanıyor…"
                self.progress_pct[ident] = 0.0
                self.changed.set()

                last_check = time.monotonic()
                drive = None

                def control():
                    nonlocal last_check
                    if drive and time.monotonic() - last_check >= 2:
                        if current_drive(drive) != drive:
                            raise ValueError("USB çıkarıldı veya değişti.")
                        last_check = time.monotonic()
                    cur_row = db.execute(
                        "SELECT state FROM jobs WHERE id=?", (ident,)
                    ).fetchone()
                    if self.stop.is_set() or not cur_row or cur_row[0] != "active":
                        raise Interrupted()

                def report(msg):
                    clean_msg = msg.strip()
                    self.progress[ident] = clean_msg
                    pct = _parse_pct(clean_msg)
                    if pct is not None:
                        self.progress_pct[ident] = pct
                    self.changed.set()

                attempt = 0
                status = "failed"
                detail = ""
                while not self.stop.is_set():
                    try:
                        v = Video(**json.loads(row["video"]))
                        drive = (
                            Stick(**json.loads(row["drive"])) if row["drive"] else None
                        )
                        target = Path(row["folder"])
                        if drive and (
                            current_drive(drive) != drive
                            or target.parent != Path(drive.mount) / "Anime"
                        ):
                            raise ValueError("USB hedefi değişti")
                        with destination(target, drive) as out:
                            check_space(out, [v], drive)
                            download(v, out, report, control)
                        status, detail = (
                            "done",
                            size((target / row["name"]).stat().st_size),
                        )
                        break
                    except Interrupted:
                        status, detail = "paused", ""
                        break
                    except (requests.RequestException, OSError) as exc:
                        if attempt < self.max_retries:
                            attempt += 1
                            wait_sec = self.retry_delay * (2 ** (attempt - 1))
                            self.progress[ident] = (
                                f"Retry {attempt}/{self.max_retries}…"
                            )
                            self.changed.set()
                            deadline = time.monotonic() + wait_sec
                            while time.monotonic() < deadline:
                                try:
                                    control()
                                except Interrupted:
                                    status, detail = "paused", ""
                                    break
                                time.sleep(min(0.1, max(0.0, deadline - time.monotonic())))
                            if status == "paused":
                                break
                            continue
                        status, detail = "failed", error(exc)
                        break
                    except Exception as exc:
                        status, detail = "failed", error(exc)
                        break
                with db:
                    db.execute(
                        "UPDATE jobs SET state=?,detail=?,updated=? WHERE id=? AND state='active'",
                        (status, detail, int(time.time()), ident),
                    )
                self.progress.pop(ident, None)
                self.progress_pct.pop(ident, None)
                self.changed.set()
