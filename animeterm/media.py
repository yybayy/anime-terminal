"""Opt-in local media inspection. No remote input protocols."""

import json
import re
import shutil
import subprocess
from pathlib import Path

from .core import EXT, clean, size

SUBS = {".srt", ".ass", ".ssa", ".vtt", ".sub"}


def matching_subs(path):
    hits = []
    for f in path.parent.iterdir():
        if f.is_file() and not f.is_symlink() and f.suffix.lower() in SUBS:
            if re.fullmatch(
                re.escape(path.stem)
                + r"(?:[._ -](?:tr|en|tur|eng|turkish|english|forced|sdh|default|full))*",
                f.stem,
                re.I,
            ):
                hits.append(f.name)
    return sorted(hits)


def inspect_file(path):
    p = Path(path).expanduser().absolute()
    if not p.is_file() or p.is_symlink() or p.suffix.lower() not in EXT:
        raise ValueError("Yerel bir video dosyası seç.")
    result = [p.name, f"{p.suffix[1:].upper()}   •   {size(p.stat().st_size)}"]
    hints = []
    if p.stat().st_size >= 2**32:
        hints.append("FAT32 sınırını aşıyor.")
    if shutil.which("ffprobe"):
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov,matroska,webm,avi,mpegts,mpeg,asf,flv,ogg",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            "-i",
            str(p),
        ]
        proc = subprocess.run(
            cmd, capture_output=True, timeout=12, stdin=subprocess.DEVNULL
        )
        if proc.returncode:
            raise ValueError("FFprobe dosyayı okuyamadı.")
        data = json.loads(proc.stdout)
        result.append(
            "FFprobe   •   "
            + clean(data.get("format", {}).get("format_long_name", "?"))
        )
        for stream in data.get("streams", []):
            typ = stream.get("codec_type")
            codec = clean(stream.get("codec_name", "?")).upper()
            lang = clean(stream.get("tags", {}).get("language", "?"))
            if typ == "video" and not stream.get("disposition", {}).get("attached_pic"):
                transfer = stream.get("color_transfer", "")
                hdr = {"smpte2084": "PQ / HDR", "arib-std-b67": "HLG / HDR"}.get(
                    transfer, ""
                )
                if any(
                    "DOVI" in s.get("side_data_type", "")
                    for s in stream.get("side_data_list", [])
                ):
                    hdr = "Dolby Vision"
                result.append(
                    f"Video   {stream.get('width', '?')}×{stream.get('height', '?')}   {codec}   {hdr}"
                )
                if codec in ("HEVC", "AV1", "VP9") or hdr:
                    hints.append("TV'nin video codec ve HDR desteğini kontrol et.")
            elif typ == "audio":
                result.append(
                    f"Ses     {lang}   {codec}   {stream.get('channel_layout') or str(stream.get('channels', '?')) + ' ch'}"
                )
                if codec in ("DTS", "TRUEHD", "EAC3", "FLAC"):
                    hints.append(f"{codec} her TV'de açılmayabilir.")
            elif typ == "subtitle":
                result.append(f"Altyazı   {lang}   {codec}")
                if codec in ("ASS", "HDMV_PGS_SUBTITLE"):
                    hints.append("TV altyazı biçimini desteklemeyebilir.")
    else:
        result.append("FFprobe bulunamadı. Akışlar ölçülemedi.")
    matches = matching_subs(p)
    result.extend("Harici   " + f for f in matches)
    return (
        result + list(dict.fromkeys(hints)) + ["Görüntüye işlenmiş yazılar algılanmaz."]
    )


def episode_number(name):
    stem = Path(name).stem
    m = re.search(
        r"(?:\bS(\d{1,2})E|\bEP?\s*|\bBölüm\s*|\s-\s*|^)(\d{1,4})(?=$|[ ._\[\]-])",
        stem,
        re.I,
    )
    return (int(m[1] or 0), int(m[2])) if m and int(m[2]) < 1500 else None


def episode_info(files):
    by_season = {}
    for video in files:
        number = episode_number(video.name)
        if number:
            by_season.setdefault(number[0], set()).add(number[1])
    ranges = []
    gaps = []
    for season, nums in sorted(by_season.items()):
        prefix = f"S{season} " if season else ""
        ranges.append(prefix + f"{min(nums)}–{max(nums)}")
        missing = sorted(set(range(min(nums), max(nums) + 1)) - nums)
        if missing:
            gaps.append(
                prefix
                + ", ".join(map(str, missing[:8]))
                + ("…" if len(missing) > 8 else "")
            )
    return " / ".join(ranges), " / ".join(gaps)
