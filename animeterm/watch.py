"""Local playback journal shared by mpv and the library."""

import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .core import STATE_DIR

COMPACT_LINES = 200
COMPACT_BYTES = 64 * 1024

# mpv owns the playlist and can finish writing even if the terminal closes.
# Only data travels through the private manifest, never executable filenames.
LUA = r"""
local utils = require('mp.utils')
local manifest = os.getenv('ANIME_TERMINAL_SESSION')
local f = assert(io.open(manifest, 'rb'))
local session = utils.parse_json(f:read('*all'))
f:close()
os.remove(manifest)
local function normpath(p)
    return (p or ''):gsub('\\', '/'):lower()
end
local entries = {}
for i, entry in ipairs(session.items) do
    entry.index = i
    entries[normpath(entry.path)] = entry
end
local current, pos, duration, saved
local function record(done)
    if not current then return end
    if not done and (not pos or pos == saved) then return end
    local out = io.open(session.log, 'ab')
    if not out then
        mp.osd_message(session.save_err or 'Could not save watch position')
        return
    end
    out:write(utils.format_json({
        key=current.key,
        path=current.path,
        name=current.name or '',
        size=current.size or 0,
        pos=done and 0 or pos,
        duration=duration or 0,
        done=done,
    }), '\n')
    out:close()
    saved = pos
    current.start = done and 0 or pos
end
local function sample()
    if not current then return end
    local value = mp.get_property_number('time-pos')
    if value and value >= 0 then pos = value end
    duration = mp.get_property_number('duration') or duration
end
mp.register_event('file-loaded', function()
    local raw = mp.get_property('path')
    current = entries[normpath(raw)]
    if not current then return end
    pos, saved, duration = current.start, nil, mp.get_property_number('duration')
    if pos > 0 and (not duration or pos < duration) then
        mp.commandv('seek', pos, 'absolute+exact')
    else
        pos = 0
    end
    record(false)
    local nextfile = session.items[current.index + 1]
    if nextfile and mp.get_property_number('playlist-pos') + 1 == mp.get_property_number('playlist-count') then
        mp.commandv('loadfile', nextfile.path, 'append')
    end
end)
mp.add_periodic_timer(2, function() sample(); record(false) end)
mp.add_hook('on_unload', 50, function() sample(); record(false) end)
mp.register_event('end-file', function(event)
    if event.reason == 'eof' then record(true) end
    current = nil
end)
"""


def _norm_path(path):
    return os.path.normcase(os.path.abspath(str(path))).replace("\\", "/")


@lru_cache(maxsize=16384)
def key(path):
    return hashlib.sha256(os.fsencode(_norm_path(path))).hexdigest()


def clock(value):
    minutes, seconds = divmod(int(value), 60)
    return f"{minutes:02}:{seconds:02}"


@dataclass(frozen=True)
class Progress:
    pos: float = 0
    duration: float = 0
    done: bool = False
    order: int = 0


class Watch:
    def __init__(self, root=STATE_DIR):
        self.root = Path(root)
        self.log = self.root / "watch-v1.jsonl"
        self.offset = 0
        self.records = {}
        self.meta = {}
        self.by_sig = {}
        self._line_count = 0
        self.refresh()
        self._maybe_compact()

    def _maybe_compact(self):
        try:
            if not self.log.is_file():
                return
            if self._line_count > COMPACT_LINES or self.log.stat().st_size > COMPACT_BYTES:
                self.compact()
        except OSError:
            pass

    def _index_sig(self, ident, path_str, name, file_size, prog):
        if name and file_size > 0:
            sig = (name.casefold(), int(file_size))
            prev = self.by_sig.get(sig)
            if prev is None or prog.order >= prev[2].order:
                self.by_sig[sig] = (ident, path_str, prog)

    def refresh(self):
        try:
            if self.log.stat().st_size == self.offset:
                return False
            with self.log.open("rb") as stream:
                if self.offset > os.fstat(stream.fileno()).st_size:
                    self.records.clear()
                    self.meta.clear()
                    self.by_sig.clear()
                    self.offset = 0
                    self._line_count = 0
                stream.seek(self.offset)
                for line in stream:
                    if not line.endswith(b"\n"):
                        break
                    self.offset += len(line)
                    self._line_count += 1
                    try:
                        data = json.loads(line)
                        ident = data["key"]
                        pos, duration = float(data["pos"]), float(data["duration"])
                        if not all(
                            math.isfinite(n) and n >= 0 for n in (pos, duration)
                        ):
                            continue
                        prev = self.records.get(ident, Progress())
                        done = data["done"] is True or (
                            prev.done and data.get("explicit_done") is not False
                        )
                        prog = Progress(pos, duration, done, self.offset)
                        self.records[ident] = prog
                        old_path, old_name, old_size = self.meta.get(ident, ("", "", 0))
                        rec_path = data.get("path") or old_path
                        rec_name = data.get("name") or old_name
                        try:
                            rec_size = int(data.get("size") or old_size or 0)
                        except (TypeError, ValueError):
                            rec_size = old_size
                        self.meta[ident] = (rec_path, rec_name, rec_size)
                        self._index_sig(ident, rec_path, rec_name, rec_size, prog)
                    except (ValueError, KeyError, TypeError, OverflowError):
                        continue
            return True
        except OSError:
            return False

    def compact(self):
        """Rewrite watch-v1.jsonl keeping only the latest record per video key."""
        if not self.records:
            return False
        ordered = sorted(self.records.items(), key=lambda kv: kv[1].order)
        try:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=self.root, prefix="watch-", suffix=".tmp", delete=False
            ) as tmp:
                tmp_name = tmp.name
                offset = 0
                new_records = {}
                new_by_sig = {}
                for ident, prog in ordered:
                    rec_path, rec_name, rec_size = self.meta.get(ident, ("", "", 0))
                    payload = {
                        "key": ident,
                        "pos": prog.pos,
                        "duration": prog.duration,
                        "done": prog.done,
                    }
                    if rec_path:
                        payload["path"] = rec_path
                    if rec_name:
                        payload["name"] = rec_name
                    if rec_size > 0:
                        payload["size"] = rec_size
                    line = (json.dumps(payload, ensure_ascii=False) + "\n").encode(
                        "utf-8"
                    )
                    tmp.write(line)
                    offset += len(line)
                    new_prog = Progress(prog.pos, prog.duration, prog.done, offset)
                    new_records[ident] = new_prog
                    if rec_name and rec_size > 0:
                        new_by_sig[(rec_name.casefold(), int(rec_size))] = (
                            ident,
                            rec_path,
                            new_prog,
                        )
            os.replace(tmp_name, self.log)
            self.records = new_records
            self.by_sig = new_by_sig
            self.offset = offset
            self._line_count = len(new_records)
            return True
        except OSError:
            return False

    def close(self):
        self._maybe_compact()

    def _file_size(self, path):
        try:
            return path.stat().st_size if path.is_file() else 0
        except OSError:
            return 0

    def get(self, path):
        p = Path(path)
        ident = key(p)
        if ident in self.records:
            return self.records[ident]
        fsize = self._file_size(p)
        if fsize > 0:
            fallback = self.by_sig.get((p.name.casefold(), fsize))
            if fallback:
                _, orig_path, prog = fallback
                # Only use signature fallback if the original file no longer exists
                # (i.e. moved between PC and USB). Keeps same-name distinct folders isolated.
                if not orig_path or not Path(orig_path).exists():
                    return prog
        return Progress()

    def _append(self, path, pos=0, duration=0, done=False, explicit_done=None):
        p = Path(path)
        fsize = self._file_size(p)
        payload = {
            "key": key(p),
            "path": str(p.absolute()),
            "name": p.name,
            "size": fsize,
            "pos": float(pos),
            "duration": float(duration),
            "done": bool(done),
        }
        if explicit_done is not None:
            payload["explicit_done"] = bool(explicit_done)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.log.open("ab") as out:
            out.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
        self.refresh()

    def set_done(self, path, done=True):
        cur = self.get(path)
        self._append(
            path,
            pos=0 if done else cur.pos,
            duration=cur.duration,
            done=done,
            explicit_done=done,
        )

    def reset(self, path):
        cur = self.get(path)
        self._append(path, pos=0, duration=cur.duration, done=False, explicit_done=False)

    def summary(self, paths):
        states = [self.get(p) for p in paths]
        last = max(range(len(states)), key=lambda i: states[i].order)
        count = sum(s.done for s in states)
        if states[last].done and not states[last].pos and count < len(paths):
            last = next(
                (i for i in range(last + 1, len(paths)) if not states[i].done),
                next(i for i, s in enumerate(states) if not s.done),
            )
        return last, count

    def prepare(self, paths, save_err=None):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.log.touch(mode=0o600, exist_ok=True)
        self.refresh()
        script = self.root / "anime_watch.lua"
        lua_bytes = LUA.encode("utf-8")
        if not script.exists() or script.read_bytes() != lua_bytes:
            with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as out:
                out.write(lua_bytes)
            os.replace(out.name, script)
        items = [
            dict(
                path=str(Path(p).absolute()),
                name=Path(p).name,
                size=self._file_size(Path(p)),
                key=key(Path(p)),
                start=self.get(p).pos,
            )
            for p in paths
        ]
        with tempfile.NamedTemporaryFile(
            mode="w",
            dir=self.root,
            prefix="session-",
            suffix=".json",
            delete=False,
            encoding="utf8",
        ) as session_file:
            json.dump(
                dict(
                    items=items,
                    log=str(self.log.absolute()),
                    save_err=save_err or "İzleme konumu kaydedilemedi",
                ),
                session_file,
                ensure_ascii=False,
            )
        options = [
            "--script=" + str(script.absolute()),
            "--no-resume-playback",
            "--no-save-position-on-quit",
            "--keep-open=no",
            "--loop-file=no",
            "--loop-playlist=no",
        ]
        return options, Path(session_file.name)
