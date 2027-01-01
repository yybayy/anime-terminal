import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from animeterm.app import Browser
from animeterm.watch import Watch, clock, key


class WatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.watch = Watch(self.root)
        self.paths = [self.root / f"Bölüm {i}.mkv" for i in (7, 8, 9)]

    def mark(self, n, pos=0, done=False):
        with self.watch.log.open("a") as f:
            print(
                json.dumps(
                    dict(key=key(self.paths[n]), pos=pos, duration=1440, done=done)
                ),
                file=f,
            )
        self.watch.refresh()

    def test_last_partial_after_restart(self):
        self.mark(0, done=True)
        self.mark(1, 751.2)
        w = Watch(self.root)
        self.assertEqual(w.summary(self.paths), (1, 1))
        self.assertEqual(clock(w.get(self.paths[1]).pos), "12:31")
        self.assertFalse(w.get(self.paths[1]).done)

    def test_folder_scope(self):
        self.mark(0, done=True)
        self.assertEqual(self.watch.summary(self.paths), (1, 1))
        self.assertFalse(self.watch.get(self.root / "other" / self.paths[0].name).done)

    def test_replay_preserves_check(self):
        self.mark(0, done=True)
        self.mark(0, 73)
        self.assertEqual(self.watch.summary(self.paths), (0, 1))

    def test_library_display(self):
        self.mark(0, done=True)
        self.mark(1, 751)
        b = Browser(None, self.root, "")
        b.win = Mock()
        b.lang = "tr"
        b.win.getmaxyx.return_value = (24, 80)
        b.watch = self.watch
        with patch.object(b, "load_library"):
            b.open_library()
        b.shelf = {self.root: self.paths}
        self.assertIn("Bölüm 8", b.shelf_view()[1][0][0])
        b.shelf_key("\n")
        self.assertEqual(b.cursor, 1)
        _, lines, _, tip = b.shelf_view()
        self.assertIn("✓", lines[0][0])
        self.assertIn("12:31 / 24:00", lines[1][0])
        self.assertIn("Devam et", tip)

    def test_bad_record(self):
        self.watch.log.write_bytes(b'junk\n{"pos": null}\n')
        self.mark(2, 500)
        self.assertEqual(self.watch.summary(self.paths), (2, 0))


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("mpv"), "needs FFmpeg and mpv"
)
class Playback(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.paths = [self.root / f"Bölüm {i}.mkv" for i in (1, 2)]
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=blue:s=128x72:d=6",
                "-c:v",
                "ffv1",
                self.paths[0],
            ],
            check=True,
        )
        shutil.copyfile(*self.paths)

    def launch(self, cmd):
        args, manifest = Watch(self.root).prepare(self.paths)
        script = self.root / "driver.lua"
        script.write_text(
            """mp.register_event('playback-restart',function()
            print("SEEN",mp.get_property_number("time-pos"))
        end)
        """
            + cmd,
            encoding="utf8",
        )
        proc = subprocess.run(
            [
                "mpv",
                "--no-config",
                "--vo=null",
                "--ao=null",
                "--speed=3",
                "--script=" + str(script),
                *args,
                "--",
                self.paths[0],
            ],
            env=dict(os.environ, ANIME_TERMINAL_SESSION=str(manifest)),
            capture_output=True,
            timeout=16,
            check=True,
        )
        self.assertFalse(manifest.exists())
        return Watch(self.root), proc.stdout.decode(errors="replace")

    def test_resume_then_autoplay(self):
        first, second = self.paths
        w, _ = self.launch("mp.add_timeout(0.75,function() mp.command('quit') end)")
        position = w.get(first).pos
        self.assertGreater(position, 0)
        self.assertFalse(w.get(first).done)
        self.assertEqual(w.get(second).order, 0)
        w, output = self.launch("")
        starts = [
            float(s.split("SEEN")[-1].strip())
            for s in output.splitlines()
            if "SEEN" in s
        ]
        self.assertTrue(any(abs(s - position) < 0.12 for s in starts), starts)
        self.assertTrue(w.get(first).done)
        self.assertTrue(w.get(second).done)

    def test_skip_is_not_completion(self):
        w, _ = self.launch(
            "mp.add_timeout(.65,function() mp.command('playlist-next') end)"
        )
        self.assertFalse(w.get(self.paths[0]).done)
        self.assertTrue(w.get(self.paths[1]).done)
