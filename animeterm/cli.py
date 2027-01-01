"""Anime Terminal • Katalogda ara, bölümleri seç, bilgisayara veya USB'ye kaydet."""

import argparse
import curses
import os
import sqlite3
import sys
from pathlib import Path

from . import __version__
from . import config as cfg_mod
from .app import Browser
from .catalog import unified_catalog
from .core import ERRORS, SITES, default_dir, error, migrate_legacy_cache, provider
from .media import inspect_file
from .subtitles import attach_folder_subs, fetch_online_tr_subs


def run():
    migrate_legacy_cache()
    cfg = cfg_mod.load()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ad", nargs="*", help="Anime adı")
    parser.add_argument("-o", "--klasor", type=Path, help="Kayıt klasörü")
    parser.add_argument(
        "--en", action="store_true", help="İngilizce altyazılı arşivi aç"
    )
    parser.add_argument(
        "--liste", action="store_true", help="Sonuçları ekrana yaz ve çık"
    )
    parser.add_argument(
        "--hd", action="store_true", help="1080p ve üstü etiketleri filtrele"
    )
    parser.add_argument(
        "--favoriler", action="store_true", help="Yalnızca favorileri göster"
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--inspect", type=Path, help="Yerel video ve altyazıları incele"
    )
    parser.add_argument(
        "--attach-subs",
        type=Path,
        help="Klasördeki harici altyazıları bölüm adlarıyla eşleştir",
    )
    parser.add_argument(
        "--fetch-subs",
        type=str,
        help="animekalesi arşivinden Türkçe altyazı indir ve eşleştir",
    )
    parser.add_argument(
        "--update", action="store_true", help="Temiz Git kopyasını güncelle veya sürüm kontrol et"
    )
    args = parser.parse_args()
    auto_update = cfg.get("auto_update") or os.environ.get("ANIME_AUTO_UPDATE") == "1"
    if args.update or (
        auto_update and not args.inspect and not args.liste and not args.attach_subs
    ):
        from .updates import check_for_updates

        if args.update:
            return check_for_updates()
        try:
            check_for_updates()
        except ERRORS as exc:
            print(error(exc), file=sys.stderr)
    if args.inspect:
        print(*inspect_file(args.inspect, lang=cfg.get("lang", "tr")), sep="\n")
        return
    if args.attach_subs:
        attached = attach_folder_subs(args.attach_subs, lang_tag="tr")
        for video, dest in attached:
            print(f"{video.name}  ←  {dest.name}")
        print(f"{len(attached)} altyazı eşleştirildi.", file=sys.stderr)
        return
    if args.fetch_subs:
        target_dir = (args.klasor or Path(".")).expanduser().absolute()
        downloaded, attached = fetch_online_tr_subs(args.fetch_subs, target_dir)
        print(
            f"{len(downloaded)} indirildi, {len(attached)} bölümle eşleştirildi.",
            file=sys.stderr,
        )
        return
    configured_dir = Path(cfg["download_dir"]) if cfg.get("download_dir") else None
    root = (args.klasor or configured_dir or default_dir()).expanduser().absolute()
    initial = " ".join(args.ad)

    def start(win):
        app = Browser(win, root, initial, args.en)
        app.hd_only = args.hd
        app.only_stars = args.favoriler
        if args.liste or win is None:
            app.rows, warning = unified_catalog(english=args.en)
            app.query = initial
            if warning:
                print(warning, file=sys.stderr)
            found = app.matches()
            for a in found:
                print(
                    a.sub + " altyazı",
                    SITES[provider(a)],
                    app.quality_label(a),
                    a.title,
                    sep=" · ",
                )
            print(f"{len(found)} kayıt", file=sys.stderr)
            return
        app.run()

    if (
        not args.liste
        and sys.stdin.isatty()
        and sys.stdout.isatty()
        and os.getenv("TERM") != "dumb"
    ):
        curses.wrapper(start)
    else:
        start(None)


def main():
    try:
        run()
    except (KeyboardInterrupt, EOFError):
        print("Çıkıldı. Yarım işler kuyrukta saklanır.")
    except ERRORS + (sqlite3.Error, curses.error) as exc:
        sys.exit("Hata: " + error(exc))
