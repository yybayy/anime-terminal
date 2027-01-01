import curses
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from animeterm import archive, catalog, player
from animeterm.app import Browser
from animeterm.core import IA, Anime
from animeterm.screen import draw
from animeterm.storage import Stick


class Unified(unittest.TestCase):
    def test_simultaneous_languages(self):
        tr = Anime("Example", "", "", "", "https://adonisfansub.com/test")
        en = Anime("Example", "", "", "", IA + "test", sub="EN")
        with (
            patch.object(catalog, "both_catalogs", return_value=([tr], "")),
            patch.object(catalog, "english_index", return_value=([en], "")),
            patch.object(catalog, "expanded_index", return_value=([en], "")),
        ):
            rows, msg = catalog.unified_catalog()
        self.assertEqual(rows, [tr, en])
        b = Browser(None, Path("."), "")
        b.win = Mock()
        b.win.getmaxyx.return_value = (24, 80)
        b.rows = rows
        b.lang = "tr"
        b.buf = "exam"
        text = [line for line, _ in b.view()[1]]
        self.assertIn("TR altyazı", text[0])
        self.assertIn("EN altyazı", text[1])

    def test_fault_isolation(self):
        with (
            patch.object(catalog, "both_catalogs", side_effect=OSError("offline")),
            patch.object(
                catalog, "english_index", return_value=(archive.english_catalog(), "")
            ),
            patch.object(catalog, "expanded_index", return_value=([], "")),
        ):
            rows, msg = catalog.unified_catalog()
        self.assertTrue(msg)
        self.assertTrue(rows)

    def test_description(self):
        doc = dict(
            identifier="sample-public",
            title="Example anime",
            description="English subtitles",
            format=["Matroska"],
        )
        self.assertEqual(archive.index_rows([doc])[-1].url, IA + "sample-public")
        doc["description"] = "without English subtitles"
        self.assertNotIn(
            IA + "sample-public", [a.url for a in archive.index_rows([doc])]
        )

    def test_streaming_updates(self):
        b = Browser(None, Path("."), "")
        b.win = Mock()
        import queue

        b.pending = queue.Queue()
        b.pending.put(("partial", archive.english_catalog(), ""))
        b.receive()
        self.assertIsNotNone(b.pending)
        self.assertTrue(b.rows)


class Local(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "One Piece"
        self.folder.mkdir()
        for file in ("ep10.mkv", "ep2.mp4", "ep2.tr.srt", "ep5.mkv.part"):
            (self.folder / file).write_bytes(b"sample")

    def test_files(self):
        files = player.library(self.root, [], [])
        self.assertEqual([f.name for f in files[self.folder]], ["ep2.mp4", "ep10.mkv"])

    def test_usb(self):
        d = Stick("dev", "test", "USB", "fat32", str(self.root), False)
        self.assertIn(self.folder, player.library(self.root / "empty", [], [d]))

    def test_profile(self):
        args = player.profile_args(self.root)
        paths = (
            [arg for arg in args if arg.startswith("--glsl-shaders=")][0]
            .split("=", 1)[1]
            .split(player.os.pathsep)
        )
        self.assertEqual(len(paths), 6)
        self.assertTrue(all(Path(p).is_file() for p in paths))
        self.assertIn("--deband-threshold=35", args)
        self.assertIn("--slang=tur,tr,eng,en", args)

    @patch("animeterm.player.shutil.which", return_value="mpv")
    @patch("animeterm.player.subprocess.Popen")
    def test_player(self, launch, which):
        video = self.folder / "ep10.mkv"
        player.play(video, False)
        self.assertEqual(launch.call_args.args[0][-2:], ["--", str(video)])
        with self.assertRaises(ValueError):
            player.play(video.with_suffix(".part"))

    @patch("animeterm.shelf.play")
    def test_navigate(self, play):
        b = Browser(None, self.root, "")
        b.win = Mock()
        b.win.getmaxyx.return_value = (24, 80)
        b.buf = "One Piece"
        with patch.object(b, "load_library"):
            b.handle(curses.KEY_F6)
        b.shelf_queue = None
        b.shelf = player.library(self.root, [], [])
        for _ in range(2):
            draw(b, *b.overlay_view())
            b.handle("\n")
        play.assert_called_once_with(
            self.folder / "ep2.mp4",
            True,
            following=[self.folder / "ep10.mkv"],
            watch=b.watch,
        )
        b.handle("\x1b")
        b.handle("\x1b")
        self.assertEqual(b.buf, "One Piece")
