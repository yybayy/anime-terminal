<p align="center">
  <b>English</b> | <a href="README.tr.md">Türkçe</a>
</p>

# anime-terminal

An interactive, cross-platform terminal app (Linux & Windows) for searching, downloading, organizing, and watching Turkish- and English-subtitled anime with `mpv` and Anime4K v4.0 shaders.

<p align="center">
  <img src="assets/screenshot.png" alt="anime-terminal screenshot" width="850" />
</p>

## Highlights

- **Unified TR + EN + DUB catalog:** Aggregates Adonis Fansub, **TürkAnime Arşivi** (6,100+ Turkish-subtitled series with Mail.ru up to 1080p, Google Drive, and Yandex Disk mirrors), Anime Deposu, Anime İndir, Internet Archive (TR Sub/Dub, EN Sub, EN Dub, Dual Audio & curated 1080p/4K collections), and Cinnet Fansub.
- **Live search & fuzzy matching:** Prefix/typo tolerance, `Tab` completion, release grouping, quality/audio hints, `1080p+` filter, on-demand live Archive.org search (`Ctrl+F`), favorites, new-item tracking, disk cache, and source-outage fallback.
- **Modern rounded-box TUI:** Responsive `curses` layout with persistent 2-row shortcut bar, half-block (`▀`) Unicode cover previews, mouse & keyboard support, and **5 complete UI languages** (`TR`, `EN`, `ES`, `RU`, `ZH`).
- **Reliable downloads & USB support:** Single/range/batch/folder downloads, persistent SQLite queue, configurable parallel workers (1–3) with exponential auto-retry, `.part` resume, FAT32 4 GiB & free-space checks, automatic USB detection & unplug protection.
- **Media Library & Anime4K playback:** Scans local and USB folders, plays with `mpv`, bundles 6 Anime4K v4.0 shaders with selectable presets (`Off` / `Light` / `Balanced CNN_M` / `High`) and configurable `hwdec` (`auto-safe` / `vaapi` / `nvdec`), persistent watch history with move-resilient fallback, compaction, and autoplay next episode.
- **Extras:** Opt-in disk-cached AniList metadata enrichment, FFprobe TV-compatibility inspector, external Turkish `.srt`/`.ass` auto-matching helper, and persistent Settings (`Ctrl+P`).

## Installation

### One-line install

- **Linux / macOS:**
  ```bash
  curl -fsSL https://raw.githubusercontent.com/yybayy/anime-terminal/main/install.sh | bash
  ```
- **Windows (PowerShell):**
  ```powershell
  irm https://raw.githubusercontent.com/yybayy/anime-terminal/main/install.ps1 | iex
  ```

### Via `pipx` / `pip`

```bash
pipx install git+https://github.com/yybayy/anime-terminal.git
```

### Prebuilt binaries

Download `anime.exe` (Windows) or `anime-linux` (Linux) from [Releases](https://github.com/yybayy/anime-terminal/releases).

## Usage

```bash
anime                    # open interactive catalog
anime "Attack on Titan"  # search directly
anime --en               # start with English index
anime --hd               # filter 1080p+ labels
anime --liste "91 days"  # print matches and exit
anime --inspect file.mkv # inspect streams & TV compatibility
anime --attach-subs DIR  # match external TR subtitles to episodes
anime --fetch-subs NAME  # fetch TR subtitles from animekalesi archive
anime --update           # update clean git checkout or check latest release
```

## Keybindings

| Area | Key | Action |
| --- | --- | --- |
| **Catalog** | `Tab` / `Enter` | Complete / open or drill into versions |
| | `F2` | Cycle subtitle/dub filter (`TR+EN` → `TR` → `EN` → `DUB`) |
| | `Ctrl+F` | Live Archive.org search for current query |
| | `Ctrl+S` / `F12` | Cycle sort (`Default` → `Score` → `4K/1080p` → `New`) |
| | `F3` / `F4` / `F5` | New updates / `1080p+` filter / Force refresh |
| | `F8` / `F9` | Toggle favorite ★ / Favorites view |
| **Global** | `F1` / `F6` / `F7` | Help / Library / Language selector (`TR`/`EN`/`ES`/`RU`/`ZH`) |
| | `F11` (`Ctrl+D`) / `Ctrl+P` / `F10` | Queue / Settings / Quit |
| **Episodes** | `Space` / `A` / `F2` / `Enter` | Mark / Select folder / Switch source / Destination |
| **Queue** | `Space` / `P` / `R` | Pause/resume item / Pause all / Resume all |
| | `D` (`Del`) / `C` / `O` / `Enter` | Remove / Clear done / Open folder / Inspect |
| **Library** | `Enter` / `V` / `I` | Play/resume / Toggle Anime4K profile / Inspect (`FFprobe`) |
| | `M` / `R` / `S` / `O` / `X` | Toggle watched / Reset pos / Attach TR subs / Open folder / Delete |

## Configuration

Stored at `~/.config/anime-terminal/config.json` (Linux) or `%APPDATA%\anime-terminal\config.json` (Windows), editable in-app via **`Ctrl+P`**:
- Download folder, UI language, parallel downloads (`1–3`), auto-retry count (`0–5`), `hwdec` mode (`auto-safe` / `vaapi` / `nvdec` / `no`), Anime4K preset (`off` / `light` / `balanced` / `high`), auto-update check, and AniList metadata enrichment.

## Architecture

- `animeterm/providers/` — Modular `Provider` registry (`adonis`, `depot`, `yandex`, `archive`, `cinnet`).
- `animeterm/core.py` — Cross-platform dirs, legacy cache migration, thread-local HTTP session.
- `animeterm/watch.py` — Normalized path + move-resilient (`name + size`) watch journal with compaction.
- `animeterm/jobs.py` — Multi-worker SQLite queue with exponential backoff retries.
- `animeterm/screen.py` & `discovery.py` — Rounded-box TUI and half-block Unicode cover renderer.
- `animeterm/anilist.py`, `subtitles.py`, `config.py`, `updates.py`.

## Disclaimer

This tool only indexes publicly accessible links and does not host any media files. Only download content you are authorized to save.
