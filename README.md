<p align="center">
  <b>English</b> | <a href="README.tr.md">Türkçe</a>
</p>

# anime-terminal

An interactive terminal user interface (TUI) for searching Turkish-subtitled anime, comparing quality and file sizes across multiple sources, and downloading episodes directly to your computer or a USB drive.

<p align="center">
  <img src="assets/screenshot.png" alt="anime-terminal screenshot" width="850" />
</p>

## Features

- **Unified catalog & simultaneous search:** Merges multiple sources (Adonis Fansub, Anime Deposu) into a single list.
- **Live search & fuzzy autocomplete:** Tolerates typos as you type (e.g. `one puch` → `One Punch Man`).
- **Auto-refresh:** Periodically updates the catalog and highlights newly added or updated entries.
- **Quality & size info:** Displays resolution and file size per episode and source.
- **Automatic USB detection (Linux & Windows):** Detects plugged-in USB drives and lets you download directly to them with free-space and FAT32 4 GiB checks.
- **Resume support:** Resumes interrupted downloads when supported by the server and skips already-downloaded files.
- **Modern terminal UI:** Fixed-screen `curses` TUI with colors, borders, and mouse support.

## Requirements

- Python 3.10+ (or a prebuilt binary from [Releases](https://github.com/yybayy/anime-terminal/releases))
- Linux or Windows
- Packages: `requests`, `beautifulsoup4` (plus `windows-curses` on Windows)

## Installation

### Prebuilt Binary (Recommended)

Download the latest binary for your OS from [Releases](https://github.com/yybayy/anime-terminal/releases):
- **Windows:** `anime.exe`
- **Linux:** `anime-linux`

### From Source

```bash
git clone https://github.com/yybayy/anime-terminal.git
cd anime-terminal
python3 -m pip install -r requirements.txt
mkdir -p ~/.local/bin
cp anime ~/.local/bin/anime
chmod +x ~/.local/bin/anime
```

## Usage

```bash
anime
```

Open directly with a search query:

```bash
anime "Attack on Titan"
```

### Keyboard Shortcuts

| Key | Action |
| --- | --- |
| `Tab` | Autocomplete anime title |
| `↑` / `↓` | Navigate list |
| `Enter` | Open / continue |
| `Space` | Toggle episode selection |
| `A` | Select all episodes |
| `F5` | Refresh catalog |
| `Esc` | Go back |
| `F10` | Quit |

## Disclaimer

This tool is only a terminal interface for browsing publicly accessible links; it does not host any video files. Distribution permissions and third-party file contents are not verified by this project.
