import curses
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from animeterm import anilist, archive, config, core, jobs, language, player, providers, screen, subtitles, transfer, turkanime, updates, watch
from animeterm.app import Browser
from animeterm.core import IA, Anime, Video
from animeterm.discovery import image_to_halfblocks


class Phase1Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_thread_local_http_session(self):
        s1 = core.session()
        s2 = core.session()
        self.assertIs(s1, s2)
        other = []
        t = threading.Thread(target=lambda: other.append(core.session()))
        t.start()
        t.join()
        self.assertEqual(len(other), 1)
        self.assertIsNot(s1, other[0])

    def test_legacy_cache_migration(self):
        legacy = self.root / "adonis-anime"
        legacy.mkdir()
        (legacy / "lang.txt").write_text("en", encoding="utf-8")
        (legacy / "katalog.json").write_text('{"a":"1"}', encoding="utf-8")
        cache_dir = self.root / "cache"
        config_dir = self.root / "config"
        moved = core.migrate_legacy_cache(legacy, cache_dir, config_dir)
        self.assertEqual(len(moved), 2)
        self.assertEqual((config_dir / "lang.txt").read_text(encoding="utf-8"), "en")
        self.assertEqual((cache_dir / "diff-katalog.json").read_text(encoding="utf-8"), '{"a":"1"}')
        self.assertFalse((legacy / "lang.txt").exists())

    def test_watch_path_normalization_compaction_and_move_fallback(self):
        wdir = self.root / "state"
        w = watch.Watch(wdir)
        # Path normalization across slash styles
        self.assertEqual(watch.key(Path("/a/b/ep1.mkv")), watch.key("/a/b/ep1.mkv"))
        self.assertIn("normpath", watch.LUA)

        # Create real file, record progress, then move to simulate PC -> USB transfer
        src = self.root / "pc" / "Show E01.mkv"
        dst = self.root / "usb" / "Show E01.mkv"
        src.parent.mkdir()
        dst.parent.mkdir()
        src.write_bytes(b"x" * 1234)
        w.set_done(src, False)
        w._append(src, pos=420.5, duration=1440, done=False)
        self.assertEqual(w.get(src).pos, 420.5)

        # While original exists, dst must NOT inherit progress (preserves folder isolation)
        dst.write_bytes(b"x" * 1234)
        self.assertEqual(w.get(dst).pos, 0)

        # After moving (src gone), dst inherits progress via name+size fallback
        src.unlink()
        self.assertEqual(w.get(dst).pos, 420.5)

        # Compaction deduplicates repeated entries
        for i in range(10):
            w._append(dst, pos=100 + i, duration=1440, done=False)
        self.assertTrue(w.compact())
        lines = w.log.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(lines), 2)

        # Manual done toggle and reset
        w.set_done(dst, True)
        self.assertTrue(w.get(dst).done)
        w.reset(dst)
        self.assertFalse(w.get(dst).done)
        self.assertEqual(w.get(dst).pos, 0)

    def test_player_atomic_and_profiles(self):
        pdir = self.root / "prof"
        pdir.mkdir()
        # Plant a stale .tmp file to verify atomic install never fails on FileExistsError
        (pdir / "Anime4K_Clamp_Highlights.glsl.tmp").write_bytes(b"stale")
        args_bal = player.profile_args(pdir, level="balanced", hwdec="auto-safe", lang="en")
        self.assertIn("--hwdec=auto-safe", args_bal)
        lua = (pdir / "anime_terminal.lua").read_text(encoding="utf-8")
        self.assertIn("Anime4K enabled", lua)

        args_light = player.profile_args(pdir, level="light", hwdec="vaapi", lang="tr")
        self.assertIn("--hwdec=vaapi", args_light)
        shaders_light = [a for a in args_light if a.startswith("--glsl-shaders=")][0].split("=", 1)[1].split(os.pathsep)
        self.assertEqual(len(shaders_light), 2)

        args_high = player.profile_args(pdir, level="high", hwdec="nvdec", lang="en")
        self.assertIn("--scale=ewa_lanczossharp", args_high)

        args_off = player.profile_args(pdir, level="off")
        self.assertFalse(any(a.startswith("--glsl-shaders=") for a in args_off))

    def test_i18n_complete_key_parity(self):
        tr_keys = set(language.LANGS["tr"].keys())
        for code in ("en", "es", "ru", "zh"):
            self.assertEqual(
                set(language.LANGS[code].keys()),
                tr_keys,
                f"Key mismatch in language '{code}'",
            )
            self.assertEqual(
                len(language.LANGS[code]["help_lines"]) > 5,
                True,
            )

    def test_provider_registry(self):
        keys = {p.key for p in providers.REGISTRY}
        self.assertTrue({"adonis", "depo", "yandex", "ia", "cinnet", "turkanime"}.issubset(keys))
        self.assertEqual(providers.provider_for("https://adonisfansub.com/foo").key, "adonis")
        self.assertEqual(providers.provider_for("https://drive.google.com/drive/folders/abc").key, "depo")
        self.assertEqual(providers.provider_for("https://yadi.sk/d/abc").key, "yandex")
        self.assertEqual(providers.provider_for(IA + "abc").key, "ia")
        self.assertEqual(providers.provider_for(core.TURKANIME + "naruto.js").key, "turkanime")


class Phase2Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_halfblock_cover_conversion(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow unavailable")
        im = Image.new("RGB", (32, 32), (100, 150, 200))
        rows = image_to_halfblocks(im, width=24, height=16)
        self.assertEqual(len(rows), 8)
        self.assertEqual(len(rows[0]), 24)
        self.assertIsInstance(rows[0][0], tuple)
        self.assertEqual(len(rows[0][0]), 2)

    def test_catalog_sub_filter_and_sort(self):
        b = Browser(None, self.root, "")
        b.win = Mock()
        b.win.getmaxyx.return_value = (36, 130)
        b.rows = [
            Anime("Alpha", "", "", "", "https://adonisfansub.com/a", score="7.2", sub="TR"),
            Anime("Beta", "", "", "", IA + "b", score="9.1", sub="EN"),
            Anime("Gamma", "", "", "", "https://adonisfansub.com/g", score="8.5", sub="TR"),
            Anime("Delta", "", "", "", IA + "d", score="8.0", sub="EN DUB"),
            Anime("Epsilon", "", "", "", IA + "e", score="8.8", sub="DUAL"),
        ]
        # F2 cycles all -> tr -> en -> dub -> all
        b.handle(curses.KEY_F2)
        self.assertEqual(b.sub_filter, "tr")
        self.assertEqual(len(b.raw_matches()), 2)
        b.handle(curses.KEY_F2)
        self.assertEqual(b.sub_filter, "en")
        self.assertEqual({a.title for a in b.raw_matches()}, {"Beta", "Epsilon"})
        b.handle(curses.KEY_F2)
        self.assertEqual(b.sub_filter, "dub")
        self.assertEqual({a.title for a in b.raw_matches()}, {"Delta", "Epsilon"})
        b.handle(curses.KEY_F2)
        self.assertEqual(b.sub_filter, "all")

        # Ctrl+S cycles default -> score -> hd -> new
        b.handle("\x13")
        self.assertEqual(b.sort_mode, "score")
        self.assertEqual([a.title for a in b.raw_matches()], ["Beta", "Epsilon", "Gamma", "Delta", "Alpha"])
        b.handle(curses.KEY_F12)
        self.assertEqual(b.sort_mode, "hd")

    def test_bottom_shortcuts_never_hidden_by_note(self):
        b = Browser(None, self.root, "")
        b.win = Mock()
        b.win.getmaxyx.return_value = (24, 80)
        b.rows = [Anime("Example", "", "", "", IA + "x")]
        b.note = "Language set: English"
        screen.draw(b, *b.view())
        actions = {hit[3] for hit in b.hits}
        self.assertIn("\t", actions)
        self.assertIn(curses.KEY_F1, actions)
        self.assertIn(curses.KEY_F6, actions)
        self.assertIn(curses.KEY_F7, actions)
        self.assertIn("\x10", actions)

    def test_queue_progress_bar_remove_and_clear_done(self):
        j = jobs.Jobs(self.root)
        self.addCleanup(j.close)
        v1 = Video("ep1.mp4", 10, "https://archive.org/download/x/ep1.mp4")
        v2 = Video("ep2.mp4", 10, "https://archive.org/download/x/ep2.mp4")
        j.submit(self.root, [v1, v2])
        rows = j.rows()
        self.assertEqual(len(rows), 2)
        j.remove(rows[0]["id"])
        self.assertEqual(len(j.rows()), 1)
        from contextlib import closing
        with closing(j.connect()) as db, db:
            db.execute("UPDATE jobs SET state='done'")
        self.assertEqual(j.clear_done(), 1)
        self.assertEqual(j.rows(), [])

    def test_library_mark_reset_and_two_step_delete(self):
        folder = self.root / "Show"
        folder.mkdir()
        ep = folder / "ep1.mkv"
        ep.write_bytes(b"video")
        b = Browser(None, self.root, "")
        b.win = Mock()
        b.win.getmaxyx.return_value = (24, 80)
        b.watch = watch.Watch(self.root / "state")
        with patch.object(b, "load_library"):
            b.open_library()
        b.shelf = {folder: [ep]}
        b.open_folder = folder
        b.shelf_items = [ep]
        b.cursor = 0
        b.shelf_key("m")
        self.assertTrue(b.watch.get(ep).done)
        b.shelf_key("r")
        self.assertFalse(b.watch.get(ep).done)
        b.shelf_key("x")
        self.assertEqual(b.confirm_delete, ep)
        self.assertTrue(ep.exists())
        with patch.object(b, "load_library"):
            b.shelf_key("x")
        self.assertFalse(ep.exists())


class Phase3Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_config_persistence_and_settings_overlay(self):
        cpath = self.root / "config.json"
        saved = config.save({"max_workers": 9, "anime4k": "high", "hwdec": "vaapi"}, cpath)
        self.assertEqual(saved["max_workers"], 3)
        self.assertEqual(saved["anime4k"], "high")
        loaded = config.load(cpath)
        self.assertEqual(loaded["hwdec"], "vaapi")
        self.assertEqual(loaded["max_retries"], 3)

        b = Browser(None, self.root, "")
        b.win = Mock()
        b.win.getmaxyx.return_value = (28, 100)
        with patch.object(config, "CONFIG_FILE", cpath), patch.object(config, "save", side_effect=lambda c: config.save(c, cpath) if False else c):
            b.handle("\x10")
            self.assertEqual(b.overlay, "settings")
            title, lines, _, _ = b.overlay_view()
            self.assertTrue(len(lines) >= 8)
            b.handle("\x1b")
            self.assertEqual(b.overlay, "")

    @patch("animeterm.jobs.download")
    def test_jobs_auto_retry_backoff(self, dl):
        attempts = {"n": 0}

        def flaky(v, path, *args):
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise OSError("temporary network blip")
            (path / v.name).write_bytes(b"ok")

        dl.side_effect = flaky
        j = jobs.Jobs(self.root, max_workers=1, max_retries=3, retry_delay=0.01)
        self.addCleanup(j.close)
        j.submit(self.root, [Video("retry.mp4", 2, "https://archive.org/download/r/retry.mp4")])
        j.start()
        for _ in range(100):
            if j.rows()[0]["state"] == "done":
                break
            time.sleep(0.02)
        self.assertEqual(j.rows()[0]["state"], "done")
        self.assertEqual(attempts["n"], 3)

    def test_anilist_offline_and_cache(self):
        client = anilist.AniList(self.root / "anilist.json")
        # Disabled returns None immediately
        self.assertIsNone(client.request("Cowboy Bebop", enabled=False))
        mock_resp = Mock()
        mock_resp.ok = True
        mock_resp.json.return_value = {
            "data": {
                "Media": {
                    "title": {"romaji": "Cowboy Bebop", "english": "Cowboy Bebop", "native": "カウボーイビバップ"},
                    "averageScore": 86,
                    "episodes": 26,
                    "genres": ["Action", "Sci-Fi"],
                    "status": "FINISHED",
                    "coverImage": {"medium": "https://s4.anilist.co/file/cover.png"},
                }
            }
        }
        fake_sess = Mock()
        fake_sess.post.return_value = mock_resp
        with patch.object(anilist, "session", return_value=fake_sess):
            client._fetch(core.norm("Cowboy Bebop"), "Cowboy Bebop")
        cached = client.get_cached("Cowboy Bebop")
        self.assertEqual(cached["score"], "8.6")
        self.assertEqual(cached["episodes"], 26)
        # Re-open from disk cache
        client2 = anilist.AniList(self.root / "anilist.json")
        self.assertEqual(client2.get_cached("Cowboy Bebop")["romaji"], "Cowboy Bebop")

    def test_external_subtitle_matching_and_attach(self):
        vid = self.root / "Show - 05 [1080p].mkv"
        sub = self.root / "turkce_altyazi_ep05.srt"
        vid.write_bytes(b"v")
        sub.write_text("1\n00:00:01,000 --> 00:00:02,000\nMerhaba\n", encoding="utf-8")
        attached = subtitles.attach_folder_subs(self.root, lang_tag="tr")
        self.assertEqual(len(attached), 1)
        expected = self.root / "Show - 05 [1080p].tr.srt"
        self.assertTrue(expected.is_file())
        # Attaching again does not overwrite
        self.assertEqual(subtitles.attach_folder_subs(self.root, lang_tag="tr"), [])

    def test_updates_latest_release(self):
        resp = Mock()
        resp.ok = True
        resp.json.return_value = {
            "tag_name": "v1.4.0",
            "html_url": "https://github.com/yybayy/anime-terminal/releases/tag/v1.4.0",
            "assets": [{"name": "anime.exe", "browser_download_url": "https://example.com/anime.exe"}],
        }
        fake_sess = Mock()
        fake_sess.get.return_value = resp
        with patch.object(updates, "session", return_value=fake_sess):
            info = updates.latest_release()
        self.assertEqual(info["tag"], "v1.4.0")
        self.assertEqual(info["assets"][0]["name"], "anime.exe")


class ExpansionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_turkanime_parse_sources_and_episodes(self):
        idx_js = '"use strict";\nwindow.INDEX = /*INDEX_START*/[["frieren","Sousou no Frieren",28,99],["naruto","Naruto",220,500]]/*INDEX_END*/;'
        rows = turkanime.parse_index(idx_js)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].sub, "TR")
        self.assertEqual(rows[0].count, "28 Bölüm")

        ep_js = 'window.__TKA__=window.__TKA__||{};window.__TKA__["frieren"]=' + json.dumps([
            {"no": 1, "links": [
                {"player": "MAIL", "fansub": "AniSekai", "url": "https://my.mail.ru/video/embed/111"},
                {"player": "GDRIVE", "fansub": "Puzzle", "url": "https://drive.google.com/file/d/ABC123/preview"},
            ]},
            {"no": 2, "links": [
                {"player": "MAIL", "fansub": "AniSekai", "url": "https://my.mail.ru/video/embed/222"},
            ]},
        ])
        mock_get = Mock()
        mock_get.content = ep_js.encode("utf-8")
        with patch.object(turkanime, "get", return_value=mock_get):
            srcs = turkanime.turkanime_sources(rows[0])
            self.assertEqual(srcs[0][0], "Mail.ru")
            self.assertIn("AniSekai", srcs[0][1])
            self.assertEqual(srcs[1][0], "Google Drive")
            eps = turkanime.turkanime_episodes(rows[0], srcs[0])
            self.assertEqual(len(eps), 2)
            self.assertEqual(eps[0].url, "https://my.mail.ru/video/embed/111")
            g_eps = turkanime.turkanime_episodes(rows[0], srcs[1])
            self.assertEqual(g_eps[0].url, "https://drive.google.com/uc?export=download&id=ABC123")

    def test_mailru_resolver_picks_highest_quality(self):
        embed_resp = Mock(text='<script>{"metadataUrl":"//my.mail.ru/+/video/meta/111"}</script>')
        meta_resp = Mock()
        meta_resp.json.return_value = {
            "videos": [
                {"key": "360p", "url": "//cdn59.my.mail.ru/low.mp4"},
                {"key": "1080p", "url": "//cdn59.my.mail.ru/hd.mp4"},
                {"key": "720p", "url": "//cdn59.my.mail.ru/mid.mp4"},
            ]
        }
        with patch.object(transfer, "get", side_effect=[embed_resp, meta_resp]):
            best = transfer._resolve_mailru("https://my.mail.ru/video/embed/111")
        self.assertEqual(best, "https://cdn59.my.mail.ru/hd.mp4")

    def test_archive_dub_tr_and_live_search(self):
        docs = [
            {"identifier": "show-dub-1", "title": "Cool Show English Dub", "format": ["MPEG4"], "subject": ["anime"]},
            {"identifier": "show-dual-2", "title": "Great Show Dual Audio 1080p FLAC", "format": ["Matroska"], "subject": ["anime"]},
        ]
        dubbed = archive.dub_rows(docs)
        self.assertEqual(dubbed[0].sub, "EN DUB")
        self.assertEqual(dubbed[1].sub, "DUAL")
        self.assertIn("FLAC", dubbed[1].genres)

        fake_resp = Mock()
        fake_resp.json.return_value = {"response": {"docs": [
            {"identifier": "tr-show-1", "title": "Basilisk Türkçe Dublaj", "format": ["MPEG4"], "subject": ["anime"]},
            {"identifier": "en-show-2", "title": "Cowboy Bebop 1080p", "format": ["Matroska"], "subject": ["anime"]},
        ]}}
        with patch.object(archive, "get", return_value=fake_resp):
            live = archive.live_archive_search("Basilisk")
        self.assertEqual(live[0].sub, "TR DUB")
        self.assertEqual(live[1].sub, "EN")

    def test_online_tr_subs_fetch_and_attach(self):
        vid = self.root / "91 Days - 01.mkv"
        vid.write_bytes(b"v")
        idx_resp = Mock()
        idx_resp.json.return_value = [{"type": "dir", "name": "91 Days", "url": "https://api.github.com/repos/ewgsta/animekalesi/contents/altyazilar/91%20Days"}]
        dir_resp = Mock()
        dir_resp.json.return_value = [{"type": "file", "name": "91 Days - 01.ass", "download_url": "https://raw.githubusercontent.com/ewgsta/animekalesi/main/a.ass"}]
        dl_resp = Mock(content=b"[Script Info]\nTitle: 91 Days\n")
        with (
            patch.object(subtitles, "ANIMEKALESI_CACHE", self.root / "ak.json"),
            patch.object(subtitles, "get", side_effect=[idx_resp, dir_resp, dl_resp]),
        ):
            downloaded, attached = subtitles.fetch_online_tr_subs("91 Days", self.root)
        self.assertEqual(len(downloaded), 1)
        self.assertTrue((self.root / "91 Days - 01.ass").is_file())
