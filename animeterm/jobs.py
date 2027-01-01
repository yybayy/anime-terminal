"""Local, single-consumer queue. No media bytes live in the database."""

import json
import os
import sqlite3
import threading
import time
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from .core import Video, error, filename, size
from .storage import Stick, check_space, current_drive, destination
from .transfer import download

STATE = (
    Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    / "anime-terminal"
)


class Interrupted(Exception):
    pass


class Jobs:
    def __init__(self, directory=STATE):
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
        self.worker = None
        self.progress = {}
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
        db = sqlite3.connect(self.path, timeout=4)
        db.row_factory = sqlite3.Row
        return db

    def start(self):
        if not self.worker:
            self.worker = threading.Thread(target=self.run, daemon=True)
            self.worker.start()

    def close(self):
        self.stop.set()
        self.wake.set()
        if self.worker:
            self.worker.join(2)
        if not self.worker or not self.worker.is_alive():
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

    def run(self):
        with closing(self.connect()) as db:
            while not self.stop.is_set():
                self.wake.clear()
                with db:
                    row = db.execute(
                        "SELECT * FROM jobs WHERE state='waiting' ORDER BY id LIMIT 1"
                    ).fetchone()
                    if (
                        row
                        and not db.execute(
                            "UPDATE jobs SET state='active' WHERE id=? AND state='waiting'",
                            (row["id"],),
                        ).rowcount
                    ):
                        continue
                if not row:
                    self.wake.wait(1)
                    continue
                ident = row["id"]
                self.progress[ident] = "Bağlanıyor…"
                self.changed.set()

                last_check = time.monotonic()

                def control():
                    nonlocal last_check
                    if drive and time.monotonic() - last_check >= 2:
                        if current_drive(drive) != drive:
                            raise ValueError("USB çıkarıldı veya değişti.")
                        last_check = time.monotonic()
                    if (
                        self.stop.is_set()
                        or db.execute(
                            "SELECT state FROM jobs WHERE id=?", (ident,)
                        ).fetchone()[0]
                        != "active"
                    ):
                        raise Interrupted()

                def report(msg):
                    self.progress[ident] = msg.strip()
                    self.changed.set()

                try:
                    v = Video(**json.loads(row["video"]))
                    drive = Stick(**json.loads(row["drive"])) if row["drive"] else None
                    target = Path(row["folder"])
                    if drive and (
                        current_drive(drive) != drive
                        or target.parent != Path(drive.mount) / "Anime"
                    ):
                        raise ValueError("USB hedefi değişti")
                    with destination(target, drive) as out:
                        check_space(out, [v], drive)
                        download(v, out, report, control)
                    status, detail = "done", size((target / row["name"]).stat().st_size)
                except Interrupted:
                    status, detail = "paused", ""
                except Exception as exc:
                    status, detail = "failed", error(exc)
                with db:
                    db.execute(
                        "UPDATE jobs SET state=?,detail=?,updated=? WHERE id=? AND state='active'",
                        (status, detail, int(time.time()), ident),
                    )
                self.progress.pop(ident, None)
                self.changed.set()
