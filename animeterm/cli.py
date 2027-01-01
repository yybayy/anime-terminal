"""Anime Terminal • Katalogda ara, bölümleri seç, bilgisayara veya USB'ye kaydet."""

import argparse
import curses
import os
import sqlite3
import sys
from pathlib import Path

from . import __version__
from .app import Browser
from .catalog import unified_catalog
from .core import ERRORS, SITES, default_dir, error, provider
from .media import inspect_file


def run():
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
        "--update", action="store_true", help="Temiz Git kopyasını güncelle"
    )
    args = parser.parse_args()
    if args.update or (
        os.environ.get("ANIME_AUTO_UPDATE") == "1"
        and not args.inspect
        and not args.liste
    ):
        from .updates import update

        if args.update:
            return update()
        try:
            update()
        except ERRORS as exc:
            print(error(exc), file=sys.stderr)
    if args.inspect:
        print(*inspect_file(args.inspect), sep="\n")
        return
    root = (args.klasor or default_dir()).expanduser().absolute()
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
