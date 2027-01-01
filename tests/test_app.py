import curses as c
import json
import queue
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from animeterm import archive, catalog, storage
from animeterm.app import Browser
from animeterm.core import IA, Anime, Video, resolution, selection, sort_videos
from animeterm.discovery import groups, hints
from animeterm.jobs import Jobs
from animeterm.media import episode_info, inspect_file
from animeterm.screen import draw
from animeterm.transfer import download


def title(s="One Punch Man", key="test"):
    return Anime(s, "", "", "", IA + key)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.v = Video("test.mp4", 4, "https://archive.org/download/test/test.mp4")
        self.drive = storage.Stick("dev", "id", "test", "fat32", str(self.root), False)


class Catalog(Base):
    def test_no_metadata(self):
        self.assertEqual(
            archive.index_rows(
                [{}, None, {"identifier": "ok", "format": ["MPEG4"], "title": None}]
            ),
            archive.english_catalog(),
        )

    def test_group(self):
        rows = [
            title("Example S01E03"),
            title("Example S02E03"),
            title("Example Movie"),
            title("Example (2020)"),
        ]
        self.assertEqual([len(g) for g in groups(rows).values()], [2, 1, 1])

    def test_resolution(self):
        self.assertEqual(resolution(["4K", "1920x1080"]), "2160p / 1080p")
        self.assertEqual(hints("2160p"), "?")
        self.assertIn("FLAC", hints("1080p FLAC 5.1"))

    def test_gaps(self):
        self.assertEqual(
            episode_info([Video(f"S01E0{i}.mp4", 0, "") for i in (1, 3)]),
            ("S1 1–3", "S1 2"),
        )

    def test_filter(self):
        self.assertEqual(selection("1,3-5", 6), [0, 2, 3, 4])
        with self.assertRaises(ValueError):
            selection("0-4", 5)

    def test_archive_outage(self):
        path = self.root / "index"
        path.write_text(
            json.dumps(
                [
                    dict(
                        identifier="abc",
                        title="Test Anime English Sub",
                        format=["MPEG4"],
                    )
                ]
            )
        )
        with (
            patch.object(archive, "INDEX_FILE", path),
            patch.object(archive, "get", side_effect=OSError),
        ):
            items, w = archive.english_index(True)
            self.assertTrue(w)
            self.assertEqual(items[-1].url, IA + "abc")

    def test_fallback(self):
        with (
            patch.object(catalog, "CACHE_DIR", self.root),
            patch.object(catalog, "catalog", return_value=[title()]) as src,
            patch.object(
                catalog, "depo_catalog", return_value=[title("Other", "other")]
            ),
        ):
            catalog.both_catalogs()
            src.side_effect = OSError
            items, w = catalog.both_catalogs(True)
            self.assertTrue(w)
            self.assertIn(title(), items)
            self.assertIn(title("Other", "other"), items)

    def test_restricted(self):
        with patch.object(archive, "get") as get:
            get.return_value.json.return_value = {"is_dark": True}
            with self.assertRaises(ValueError):
                archive.extra_videos(title())


class UI(Base):
    def setUp(self):
        super().setUp()
        self.b = b = Browser(None, self.root, "")
        b.lang = "tr"
        b.win = Mock()
        b.refresh = Mock()
        b.rows = [title(), title("Other", "other")]
        b.win.getmaxyx.return_value = (24, 80)

    def paint(self):
        b = self.b
        draw(b, *(b.overlay_view() if b.overlay else b.view()))

    def key(self, k):
        self.b.handle(k)
        self.paint()

    def click(self, action):
        y, x, _, _ = next(hit for hit in self.b.hits if hit[3] == action)
        with patch("curses.getmouse", return_value=(0, x, y, 0, c.BUTTON1_CLICKED)):
            self.key(c.KEY_MOUSE)

    @patch("animeterm.shelf.library", return_value={})
    def test_keyboard_mouse(self, scan):
        for dims in ((24, 80), (36, 135)):
            b = self.b
            b.win.getmaxyx.return_value = dims
            b.buf = "one puch"
            self.paint()
            self.assertEqual(b.results[0].title, "One Punch Man")
            self.click("\t")
            self.assertEqual(b.buf, "One Punch Man")
            self.click(c.KEY_F1)
            self.assertEqual(b.overlay, "help")
            self.key("\x1b")
            self.key(c.KEY_F6)
            self.assertEqual(b.overlay, "library")
            self.key("\x1b")
            self.assertTrue(b.rows)
            b.rows = [title()]
            self.paint()
            self.click(("row", 0))
            self.assertEqual(b.cursor, 0)

    def test_group_navigation(self):
        b = self.b
        b.english = True
        b.rows = [title("Example E01"), title("Example E02", "b")]
        self.paint()
        self.assertEqual(len(b.results), 1)
        self.key("\n")
        self.assertEqual(len(b.results), 2)
        self.key("\x1b")
        self.assertEqual(len(b.results), 1)

    def test_anchor(self):
        b = self.b
        self.paint()
        b.pending = queue.Queue()
        b.pending.put(("catalog", list(reversed(b.rows)), ""))
        with patch("animeterm.app.catalog_changes", return_value=[]):
            b.receive()
        self.assertEqual(b.cursor, 1)

    def test_seasons(self):
        b = self.b
        b.anime = title()
        b.mode = "episodes"
        files = sort_videos([Video("01.mp4", 4, "", section=s) for s in ["s1", "s2"]])
        for n in range(2):
            b.pending = queue.Queue()
            b.pending.put(("episodes", (("host", "quality", "url"), files), ""))
            b.receive()
            self.paint()
            if n == 0:
                self.key("\n")
        self.assertEqual(b.files, [files[0]])

    @patch("animeterm.app.scan_usb", return_value=[])
    def test_confirm(self, scan):
        b = self.b
        b.mode = "episodes"
        b.anime = title()
        b.source = ("Test", "", "")
        b.files = [self.v, Video("2.mp4", 2, "")]
        b.jobs = Mock()
        self.paint()
        self.click(("row", 1))
        self.key("\n")
        self.assertTrue(b.ask_target)
        self.key("\n")
        b.jobs.submit.assert_not_called()
        self.key("\n")
        self.assertEqual(b.jobs.submit.call_args.args[1], [b.files[1]])


class Transfers(Base):
    def test_unplug(self):
        with patch.object(storage, "scan_usb", return_value=[]):
            with self.assertRaises(ValueError):
                storage.current_drive(self.drive)

    def test_fat32(self):
        with self.assertRaises(ValueError):
            storage.check_space(self.root, [Video("big.mp4", 2**32, "")], self.drive)

    def test_duplicate(self):
        (self.root / self.v.name).write_bytes(b"old")
        with self.assertRaises(ValueError):
            download(self.v, self.root)
        self.assertEqual((self.root / self.v.name).read_bytes(), b"old")

    @patch("animeterm.transfer.stream")
    def test_resume(self, stream):
        response = stream.return_value.__enter__.return_value
        response.status_code = 200
        response.headers = {"Content-Length": "4"}

        def broken():
            yield b"ab"
            raise OSError("disconnected")

        response.iter_content.return_value = broken()
        with self.assertRaises(OSError):
            download(self.v, self.root)
        response.status_code = 206
        response.headers = {"Content-Length": "2", "Content-Range": "bytes 2-3/4"}
        response.iter_content.return_value = [b"cd"]
        download(self.v, self.root, lambda _: None)
        stream.assert_called_with(self.v.url, 2)
        self.assertEqual((self.root / self.v.name).read_bytes(), b"abcd")

    @patch("animeterm.transfer.stream")
    def test_wrong_size(self, stream):
        response = stream.return_value.__enter__.return_value
        response.status_code = 200
        response.headers = {"Content-Length": "8"}
        with self.assertRaises(ValueError):
            download(self.v, self.root)

    def test_restart(self):
        jobs = Jobs(self.root)
        jobs.submit(self.root, [self.v, self.v])
        jobs.close()
        jobs = Jobs(self.root)
        self.addCleanup(jobs.close)
        self.assertEqual([j["state"] for j in jobs.rows()], ["paused"])
        jobs.action()
        self.assertEqual(jobs.rows()[0]["state"], "waiting")
        jobs.action(pause=True)
        self.assertEqual(jobs.rows()[0]["state"], "paused")

    @patch("animeterm.jobs.download")
    def test_worker_retry(self, dl):
        def finish(v, path, *args):
            if dl.call_count == 1:
                raise OSError("offline")
            (path / v.name).write_bytes(b"abcd")

        dl.side_effect = finish
        jobs = Jobs(self.root)
        self.addCleanup(jobs.close)
        jobs.submit(self.root, [self.v])
        jobs.start()
        for state in ("failed", "done"):
            if state == "done":
                jobs.action()
            for _ in range(100):
                if jobs.rows()[0]["state"] == state:
                    break
                time.sleep(0.02)
            self.assertEqual(jobs.rows()[0]["state"], state)
        self.assertEqual(jobs.submit(self.root, [self.v]), 0)

    @patch("animeterm.media.shutil.which", return_value=None)
    def test_subtitles(self, which):
        p = self.root / "example.mp4"
        p.touch()
        p.with_suffix(".tr.srt").touch()
        self.assertIn("Harici   example.tr.srt", inspect_file(p))

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg unavailable"
    )
    def test_probe(self):
        p = self.root / "clip.mkv"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=black:s=160x90:d=0.2",
                "-c:v",
                "ffv1",
                str(p),
            ],
            check=True,
        )
        self.assertIn("160×90", " ".join(inspect_file(p)))


class Extra(Base):
    def test_number_after_grouping(self):
        b = Browser(None, self.root, "", True)
        b.win = Mock()
        b.rows = [title("Example E01"), title("Example E02", "b"), title("Other", "c")]
        b.buf = "2"
        self.assertEqual(b.matches(), [b.rows[2]])

    def test_conflicting_sources(self):
        jobs = Jobs(self.root)
        self.addCleanup(jobs.close)
        jobs.submit(self.root, [self.v])
        with self.assertRaises(ValueError):
            jobs.submit(self.root, [Video(self.v.name, 4, "other")])

    def test_usb_removed_at_confirmation(self):
        b = Browser(None, self.root, "")
        b.drives = [self.drive]
        b.drive = self.drive
        b.chosen = [self.v]
        with patch("animeterm.app.scan_usb", return_value=[]):
            b.poll_usb(True)
        self.assertTrue(b.ask_target)
        self.assertIsNone(b.drive)

    def test_update_guard(self):
        from animeterm.updates import update

        with self.assertRaises(ValueError):
            update(self.root)

    def test_queue_does_not_fall_back(self):
        jobs = Jobs(self.root)
        self.addCleanup(jobs.close)
        folder = self.root / "Anime" / "Example"
        jobs.submit(folder, [self.v], self.drive)
        with (
            patch("animeterm.storage.scan_usb", return_value=[]),
            patch("animeterm.jobs.download") as dl,
        ):
            jobs.start()
            for _ in range(100):
                if jobs.rows()[0]["state"] == "failed":
                    break
                time.sleep(0.02)
            self.assertEqual(jobs.rows()[0]["state"], "failed")
            dl.assert_not_called()
            self.assertFalse(folder.exists())
