"""Local playback journal shared by mpv and the library."""

import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .jobs import STATE

# mpv owns the playlist and can finish writing even if the terminal closes.
# Only data travels through the private manifest, never executable filenames.
LUA = r"""
local utils = require('mp.utils')
local manifest = os.getenv('ANIME_TERMINAL_SESSION')
local f = assert(io.open(manifest, 'rb'))
local session = utils.parse_json(f:read('*all'))
f:close()
os.remove(manifest)
local entries = {}
for i, entry in ipairs(session.items) do
    entry.index = i
    entries[entry.path] = entry
end
local current, pos, duration, saved
local function record(done)
    if not current then return end
    if not done and (not pos or pos == saved) then return end
    local out = io.open(session.log, 'ab')
    if not out then
        mp.osd_message('İzleme konumu kaydedilemedi')
        return
    end
    out:write(utils.format_json({key=current.key, pos=done and 0 or pos,
        duration=duration or 0, done=done}), '\n')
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
    current = entries[mp.get_property('path')]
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


@lru_cache(maxsize=16384)
def key(path):
    return hashlib.sha256(
        os.fsencode(os.path.normcase(str(path.absolute())))
    ).hexdigest()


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
    def __init__(self, root=STATE):
        self.root = root
        self.log = root / "watch-v1.jsonl"
        self.offset = 0
        self.records = {}
        self.refresh()

    def refresh(self):
        try:
            if self.log.stat().st_size == self.offset:
                return False
            with self.log.open("rb") as stream:
                if self.offset > os.fstat(stream.fileno()).st_size:
                    self.records.clear()
                    self.offset = 0
                stream.seek(self.offset)
                for line in stream:
                    if not line.endswith(b"\n"):
                        break
                    self.offset += len(line)
                    try:
                        data = json.loads(line)
                        ident = data["key"]
                        pos, duration = float(data["pos"]), float(data["duration"])
                        if not all(
                            math.isfinite(n) and n >= 0 for n in (pos, duration)
                        ):
                            continue
                        self.records[ident] = Progress(
                            pos,
                            duration,
                            data["done"] is True
                            or self.records.get(ident, Progress()).done,
                            self.offset,
                        )
                    except (ValueError, KeyError, TypeError, OverflowError):
                        continue
            return True
        except OSError:
            return False

    def get(self, path):
        return self.records.get(key(path), Progress())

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

    def prepare(self, paths):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.log.touch(mode=0o600, exist_ok=True)
        self.refresh()
        script = self.root / "anime_watch.lua"
        if not script.exists() or script.read_bytes() != LUA.encode():
            with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as out:
                out.write(LUA.encode())
            os.replace(out.name, script)
        items = [
            dict(path=str(p.absolute()), key=key(p), start=self.get(p).pos)
            for p in paths
        ]
        with tempfile.NamedTemporaryFile(
            mode="w",
            dir=self.root,
            prefix="session-",
            suffix=".json",
            delete=False,
            encoding="utf8",
        ) as session:
            json.dump(
                dict(items=items, log=str(self.log.absolute())),
                session,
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
        return options, Path(session.name)
