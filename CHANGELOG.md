# Changes

## Unreleased · 1.4 development

### Catalog Expansion
- Added **TürkAnime Arşivi** provider (`animeterm/turkanime.py`, `animeterm/providers/turkanime.py`): indexes 6,100+ Turkish-subtitled anime with Mail.ru (direct MP4 up to 1080p with HTTP 206 Range), Google Drive, and Yandex Disk mirrors.
- Added Mail.ru highest-resolution MP4 resolver and lazy Yandex public file resolver in `animeterm/transfer.py`.
- Expanded Internet Archive indexes (`animeterm/archive.py`) with Turkish Sub/Dub (`tr-ia-v1.json`), English Dub & Dual Audio (`en-dub-v1.json`), curated 1080p/4K anime collections (`en-col-v1.json`), and on-demand live search (`Ctrl+F`).
- Added online Turkish subtitle fetching from `ewgsta/animekalesi` (232 series) in `animeterm/subtitles.py` (`--fetch-subs` and Library `S` fallback).
- Extended `F2` catalog filter to 4 modes: `TR+EN → TR → EN → DUB`.
- Included verified live seasonal Drive folders from `AnimeDeposuArsiv`.

### Phase 1 — Stability & Architecture
- Cross-platform cache/config/state directories (`XDG` on Linux, `LOCALAPPDATA`/`APPDATA` on Windows) with automatic migration from legacy `~/.cache/adonis-anime/`.
- Thread-local `requests.Session` in `core.py` for safe concurrent HTTP requests.
- Normalized Windows/Linux paths in `watch.py` and mpv Lua, move-resilient `name + size` fallback key (keeping folder isolation intact), and automatic `watch-v1.jsonl` compaction.
- Atomic temp-file installation for shaders/Lua in `player.py`, configurable `hwdec` (default `auto-safe`), selectable Anime4K levels (`off`, `light`, `balanced`, `high`), and localized mpv OSD messages.
- Complete centralized 5-language i18n (`tr`, `en`, `es`, `ru`, `zh`) across all screens and overlays.
- Modular `animeterm/providers/` registry and updated recursive zipapp builder (`tools/build.py`).
- Removed unused `assets/screenshot.jpg`.

### Phase 2 — Modern UI & UX
- Rounded-box TUI layout (`╭─╮`) with persistent 2-row bottom shortcut bar (notifications never hide shortcuts).
- Half-block (`▀`) Unicode cover previews with collision-free dynamic 256-color pair allocation.
- Catalog quick controls: `F2` subtitle filter cycle (`TR+EN → TR → EN`) and `Ctrl+S`/`F12` sort cycle (`Default → Score → 4K/1080p → New`).
- Queue (`F11`): visual progress bars, delete (`D`/`Del`), clear finished (`C`), open folder (`O`).
- Library (`F6`): inspect (`I`), toggle watched (`M`), reset position (`R`), attach external subtitles (`S`), open folder (`O`), two-step delete (`X`).

### Phase 3 — Settings, Engine, Metadata, Subtitles & Packaging
- Persistent `config.json` and in-app Settings screen (`Ctrl+P`).
- Multi-worker SQLite download queue (1–3 workers) with exponential backoff retries.
- Optional disk-cached AniList GraphQL metadata enrichment.
- External Turkish subtitle matching/attaching helper (`--attach-subs` and Library `S`).
- `pyproject.toml`, `install.sh`, `install.ps1`, and GitHub Releases API version check in `updates.py`.

## 1.3 development

- Search TR and EN together, including additional Yandex and archive results.
- Browse local folders with F6 and play videos with mpv. Toggle Anime4K during playback.

## 1.2 development

- Search the expanded English index and drill into grouped editions. Compare label estimates with local FFprobe stream details and external subtitle matches.
- Browse while transfers run. Pause, retry and reopen queue history. Interrupted transfers start paused.
- Review folder scope, possible episode gaps, free space and FAT32 limits before confirming a transfer.
- Use contextual controls, keyboard and mouse navigation, a responsive details panel and cover previews.
- Separate source adapters, cache last successful catalogs and add offline tests and zipapp packaging.
