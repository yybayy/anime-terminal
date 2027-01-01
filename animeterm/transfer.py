import hashlib
import os
import re
import shutil
import time
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .core import YANDEX, filename, get, size


def _resolve_mailru(embed_url):
    """Resolve a my.mail.ru embed URL to its highest-resolution direct MP4 URL."""
    page = get(embed_url).text
    m = re.search(r'"metadataUrl"\s*:\s*"([^"]+)"', page)
    if not m:
        raise ValueError("Mail.ru video bilgisi bulunamadı.")
    meta_url = m.group(1)
    if meta_url.startswith("//"):
        meta_url = "https:" + meta_url
    data = get(meta_url).json()
    videos = [
        v for v in (data.get("videos") or []) if isinstance(v, dict) and v.get("url")
    ]
    if not videos:
        raise ValueError("Mail.ru indirilebilir video sunmadı.")

    def _q(item):
        qm = re.search(r"(\d+)", str(item.get("key") or "0"))
        return int(qm.group(1)) if qm else 0

    best = max(videos, key=_q)
    direct = best["url"]
    if direct.startswith("//"):
        direct = "https:" + direct
    return direct


def _resolve_yandex(public_url):
    """Resolve a yadi.sk public file URL to a fresh direct download URL."""
    data = get(YANDEX, params={"public_key": public_url}).json()
    direct = data.get("file")
    if not direct or not isinstance(direct, str):
        raise ValueError("Yandex Disk indirme bağlantısını sunmadı.")
    return direct


def stream(url, offset):
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    if url.startswith("https://my.mail.ru/"):
        url = _resolve_mailru(url)
    elif url.startswith("https://yadi.sk/"):
        url = _resolve_yandex(url)
    elif url.startswith("https://www.mediafire.com/file/"):
        page = BeautifulSoup(get(url).content, "html.parser")
        button = page.select_one("a#downloadButton[href]")
        if not button or not re.fullmatch(
            r"https://download[0-9]*\.mediafire\.com/[^ ]+", button["href"]
        ):
            raise ValueError("MediaFire indirme bağlantısını sunmadı.")
        url = button["href"]
    for _ in range(3):
        dest = urlparse(url)
        host = dest.hostname or ""
        if dest.scheme != "https" or not (
            host in ("drive.google.com", "drive.usercontent.google.com")
            or host == "archive.org"
            or re.fullmatch(r"download[0-9]*\.mediafire\.com", host)
            or host.endswith((".yandex.ru", ".yandex.net", ".yandex.com"))
            or host.endswith((".my.mail.ru", ".mail.ru"))
        ):
            raise ValueError("Beklenmeyen indirme adresi.")
        r = get(url, stream=True, headers=headers)
        mime = r.headers.get("Content-Type", "").split(";")[0].lower()
        if mime.startswith("video/") or mime in (
            "application/octet-stream",
            "application/x-matroska",
            "binary/octet-stream",
            "application/mp4",
            "application/force-download",
        ):
            return r
        with r:
            if mime != "text/html" or host not in (
                "drive.google.com",
                "drive.usercontent.google.com",
            ):
                raise ValueError("Kaynak video göndermedi.")
            form = BeautifulSoup(r.content, "html.parser").select_one(
                "form#download-form[action]"
            )
            if not form:
                raise ValueError(
                    "Drive indirme izni vermedi. Kota veya erişim sorunu olabilir."
                )
            params = {
                i["name"]: i.get("value", "")
                for i in form.select("input[type=hidden][name]")
            }
            url = (
                requests.Request("GET", urljoin(r.url, form["action"]), params=params)
                .prepare()
                .url
            )
    raise ValueError("Drive indirmeyi başlatamadı.")


def download(v, folder, progress=print, control=lambda: None):
    control()
    target = folder / filename(v.name)
    part = target.with_name(target.name + ".part")
    if folder.is_symlink() or target.is_symlink() or part.is_symlink():
        raise ValueError("Sembolik bağlantıya yazılmadı.")
    if target.exists():
        if v.size and target.stat().st_size == v.size:
            if v.checksum:
                digest = hashlib.sha256()
                with target.open("rb") as file:
                    for chunk in iter(lambda: file.read(1024 * 1024), b""):
                        digest.update(chunk)
                if digest.hexdigest() != v.checksum:
                    raise ValueError("Aynı isimli dosyanın içeriği farklı.")
            progress("  Zaten var, atlandı.")
            return
        raise ValueError("Aynı adlı dosya mevcut, üzerine yazılmadı.")
    offset = part.stat().st_size if part.exists() else 0
    if v.size and offset > v.size:
        raise ValueError("Geçici dosya beklenenden büyük.")
    if not v.size or offset < v.size:
        with stream(v.url, offset) as r:
            if r.status_code == 206:
                if not r.headers.get("Content-Range", "").startswith(
                    f"bytes {offset}-"
                ):
                    raise ValueError("Sunucu yanlış aralık döndürdü.")
            else:
                offset = 0
            length = int(r.headers.get("Content-Length", 0))
            total = v.size or (offset + length if length else 0)
            if length and offset + length != total:
                raise ValueError("Sunucudaki dosya boyutu değişmiş.")
            if total - offset > shutil.disk_usage(folder).free:
                raise ValueError("Diskte yeterli yer yok.")
            start = last = time.monotonic()
            done = offset
            with part.open("ab" if offset else "wb") as f:
                for block in r.iter_content(512 * 1024):
                    control()
                    if done == 0 and block.startswith(
                        (b"MZ", b"\x7fELF", b"#!", b"PK\x03\x04")
                    ):
                        raise ValueError(
                            "Video yerine program veya arşiv geldi. Kaydedilmedi."
                        )
                    if total and done + len(block) > total:
                        raise ValueError("Beklenenden fazla veri geldi.")
                    f.write(block)
                    done += len(block)
                    now = time.monotonic()
                    if now - last > 0.35:
                        pct = f"%{100 * done / total:5.1f}" if total else ""
                        rate = (done - offset) / (now - start)
                        eta = int((total - done) / max(rate, 1)) if total else None
                        remain = (
                            f"  ~{eta // 60:02}:{eta % 60:02}"
                            if eta is not None
                            else ""
                        )
                        progress(
                            f"{pct}  {size(done)} / {size(total)}  {size(rate)}/s{remain}"
                        )
                        last = now
                f.flush()
                os.fsync(f.fileno())
            if not done or (total and done != total):
                raise ValueError(
                    "Dosya eksik kaldı. Yeniden seçerek devam edebilirsin."
                )
    if v.checksum:
        digest = hashlib.sha256()
        with part.open("rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                control()
                digest.update(block)
        if digest.hexdigest() != v.checksum:
            raise ValueError(f"Dosya doğrulanamadı. Yeniden başlamak için taşı: {part}")
    if target.exists():
        raise ValueError("Hedef dosya zaten var.")
    control()
    part.rename(target)
    progress(f"  Tamamlandı · {size(target.stat().st_size)}                         ")
