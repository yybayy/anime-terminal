[English](README.md) · [Türkçe](README.tr.md)

# Anime Terminal

Search anime catalogs, compare editions and queue episodes for a computer or USB drive. A keyboard and mouse interface for Linux and Windows.

## First download

1. Start typing a title. Try `one puch`, press **Tab** to complete, then **↑ ↓** and **Enter** to open a result.
2. Choose an edition, source or folder when offered. Press **Enter** for one episode, **Space** to mark several or **A** for the open folder.
3. Press **Enter** to choose a destination. Select a computer or USB drive, review the size, possible gaps and free space, then confirm with **Enter**.
4. **Esc** returns to browsing while the queue runs. **F11** or **Ctrl+D** opens the queue. **Space** pauses or retries one job. **P** pauses all and **R** retries paused and failed jobs. Press **Enter** on a completed file for TV playback details.

| Key | Action |
| --- | --- |
| F1 · F2 | Help and text commands · change source from episode list |
| F3 · F4 · F5 | Recent changes · known 1080p+ labels · refresh |
| F6 · F7 | Library · interface language |
| F8 · F9 | Toggle star · favorites |
| ← → · Esc · F10 | Page · clear or go back · exit |

Use an 80×24 terminal or expand to 135×36 for details and available cover previews. Some messages are only available in Turkish or English.

## Local playback

Press **F6** or **Ctrl+L** for the library. It scans the download directory, completed destinations and the Anime directory on mounted USB drives. Videos at the USB root and one folder below are included. Use **F5** to rescan, **Enter** to open folders and play episodes, and **Esc** to return.

**Continue watching** — The library selects your most recent folder and episode. Press **Enter** to resume at the displayed time. **✓** means watched to the end and **▶** marks a partial viewing. Skipping an episode does not mark it complete. Playback continues through the remaining videos in the same folder in natural filename order, then stops.

Position is saved every two seconds during playback and on normal exit. Only videos started from the library are tracked. History stays on this computer and is keyed by file path. Moving files or changing a USB mount path can break the match. To clear progress, close mpv and the app, then remove `watch-v1.jsonl` from the local state directory.

Install mpv on PATH for playback. **V** switches between system defaults and the app profile. The latter uses six [Anime4K v4.0](https://github.com/bloc97/Anime4K) shaders, debanding, stereo audio and Turkish-first subtitles. In mpv, press **F2** to enable the chain and **F3** to disable it. Upscaling affects playback only. Linux uses VAAPI and other platforms use automatic hardware decoding. Shader licenses are included in each source file. Existing mpv and Haruna settings are untouched. User extensions such as uosc are not bundled.

## Install from main

Use Python 3.10+ and Git. [Release binaries](https://github.com/yybayy/anime-terminal/releases) can lag behind main.

```sh
git clone https://github.com/yybayy/anime-terminal.git
cd anime-terminal
```

**Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python anime
```

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe anime
```

Optional FFmpeg provides ffprobe for local stream inspection. Linux USB detection uses lsblk. Mount the drive in the file manager or install udisksctl.

## Commands

Use the virtual environment interpreter above for python.

```sh
python anime "One Punch"
python anime --en --hd --liste
python anime --favoriler -o "Anime"
python anime --inspect "video.mkv"
python anime --update
python -m unittest discover -s tests -v
python tools/build.py anime.pyz
```

Updates fast-forward a clean official main checkout. Opt in to updating on startup with `ANIME_AUTO_UPDATE=1`. Restart to load changes and rerun the pip step when requirements change. The Python zipapp requires the same dependencies and does not self-update.

## Sources and limits

One search combines Adonis Fansub, Anime Deposu, Anime İndir, Internet Archive and Cinnet Fansub. TR and EN are inferred from source or publisher labels. English matches include descriptions and subtitle groups. --en limits results to English. Additional Yandex listings are curated. Turkish listings refresh about every two minutes and the English index every six hours. F5 bypasses the cache. A previous snapshot can be used during outages.

Title grouping and episode gaps are estimates. Source and filename labels cannot verify subtitles, audio, native 4K or HDR. F4 excludes unknown quality. FFprobe inspects selected local files only. Burned-in text is not detected. Matching sidecars such as video.en.srt are listed.

Transfers run one at a time and pause on exit. Resume depends on server support. Reopen the source if a link expires. FAT32 files must be smaller than 4 GiB. This project hosts no media and cannot verify third-party files or permissions. Download only content you are authorized to save.

## Privacy and uninstall

Close the app and remove its project directory and any launcher you installed. Local state under your home directory includes links, paths and queue history in .local/state/anime-terminal, catalogs in .cache/anime-terminal and .cache/adonis-anime, and preferences in .config/anime-terminal. XDG settings may override these paths. Remove those directories separately if desired. Downloaded files remain in your chosen destination.
