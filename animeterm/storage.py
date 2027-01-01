import json
import os
import shutil
import subprocess
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path

from .core import clean, filename, size


@dataclass(frozen=True)
class Stick:
    device: str
    uuid: str
    label: str
    fs: str
    mount: str
    readonly: bool
    boot: bool = False

    @property
    def identity(self):
        return self.device, self.uuid, self.label, self.fs

    @property
    def name(self):
        return self.label or Path(self.device).name


def scan_usb():
    if os.name == "nt":
        import ctypes
        import string

        kernel32 = ctypes.windll.kernel32
        DRIVE_REMOVABLE = 2
        bitmask = kernel32.GetLogicalDrives()
        drives = []
        for idx, letter in enumerate(string.ascii_uppercase):
            if not (bitmask & (1 << idx)):
                continue
            root = f"{letter}:\\"
            if kernel32.GetDriveTypeW(root) != DRIVE_REMOVABLE:
                continue
            vol_name = ctypes.create_unicode_buffer(261)
            fs_name = ctypes.create_unicode_buffer(261)
            serial = ctypes.c_ulong(0)
            max_len = ctypes.c_ulong(0)
            flags = ctypes.c_ulong(0)
            if not kernel32.GetVolumeInformationW(
                root,
                vol_name,
                261,
                ctypes.byref(serial),
                ctypes.byref(max_len),
                ctypes.byref(flags),
                fs_name,
                261,
            ):
                continue
            readonly = bool(flags.value & 0x00080000)  # FILE_READ_ONLY_VOLUME
            drives.append(
                Stick(
                    root,
                    f"{serial.value:08X}",
                    clean(vol_name.value),
                    fs_name.value,
                    root,
                    readonly,
                    False,
                )
            )
        return list(dict.fromkeys(drives))

    cmd = ["lsblk", "-Jp", "-o", "NAME,TYPE,TRAN,FSTYPE,LABEL,MOUNTPOINTS,RO,UUID"]
    result = subprocess.run(cmd, capture_output=True, timeout=3, check=True)
    drives = []

    def visit(row, usb=False, ro=False, live=False):
        usb = usb or row.get("tran") == "usb"
        ro = ro or bool(row.get("ro"))
        fs = row.get("fstype") or ""
        paths = [p for p in row.get("mountpoints", []) if p and p.startswith("/")]
        if any(
            p in ("/", "/boot", "/home", "/boot/efi", "/usr", "/var") for p in paths
        ):
            return
        if (
            usb
            and row["type"] in ("disk", "part", "crypt")
            and fs
            and fs
            not in (
                "swap",
                "crypto_LUKS",
                "LVM2_member",
                "linux_raid_member",
                "iso9660",
            )
        ):
            boot = live and (row.get("label") or "").upper() in ("BOOT", "EFI", "ESP")
            drives.append(
                Stick(
                    row["name"],
                    row.get("uuid"),
                    clean(row.get("label") or ""),
                    fs,
                    paths[0] if paths else "",
                    ro,
                    boot,
                )
            )
        for sub in row.get("children", []):
            visit(sub, usb, ro, live or fs == "iso9660")

    for item in json.loads(result.stdout)["blockdevices"]:
        visit(item)
    return list(dict.fromkeys(drives))


def current_drive(drive, mount=False):
    fresh = next((x for x in scan_usb() if x.identity == drive.identity), None)
    if not fresh:
        raise ValueError("USB çıkarıldı veya değişti. Hedefi tekrar seç.")
    if fresh.boot:
        raise ValueError(
            "Bu bir kurulum belleğinin önyükleme bölümü. Farklı bir hedef seç."
        )
    if fresh.readonly:
        raise ValueError("Bu USB salt okunur. Başka bir hedef seç.")
    if not fresh.mount and mount and shutil.which("udisksctl"):
        subprocess.run(
            ["udisksctl", "mount", "--no-user-interaction", "-b", fresh.device],
            capture_output=True,
            timeout=15,
        )
        return current_drive(fresh)
    if not fresh.mount or not os.path.ismount(fresh.mount):
        raise ValueError("USB bağlı değil. Dosya yöneticisinde açıp tekrar seç.")
    if not os.access(fresh.mount, os.W_OK) or (
        hasattr(os, "statvfs") and os.statvfs(fresh.mount).f_flag & os.ST_RDONLY
    ):
        raise ValueError("USB yazmaya kapalı. Başka bir hedef seç.")
    return fresh


def free_bytes(folder):
    while not folder.exists() and folder.parent != folder:
        folder = folder.parent
    return shutil.disk_usage(folder).free


def check_space(folder, videos, drive):
    required = 0
    if folder.is_symlink():
        raise ValueError("Bağlantı olan klasöre yazılamaz.")
    for video in videos:
        if (
            drive
            and drive.fs.lower() in ("vfat", "fat", "fat32", "msdos")
            and video.size >= 2**32
        ):
            raise ValueError(
                "FAT32 tek dosyada 4 GiB desteklemiyor. Farklı bir hedef seç."
            )
        target = folder / filename(video.name)
        part = target.with_name(target.name + ".part")
        if target.exists() and target.stat().st_size == video.size:
            continue
        required += max(0, video.size - (part.stat().st_size if part.exists() else 0))
    if required > free_bytes(folder):
        raise ValueError(f"Boş alan yetersiz. {size(required)} gerekiyor.")


@contextmanager
def destination(folder, drive):
    if not drive:
        folder.mkdir(parents=True, exist_ok=True)
        yield folder
        return
    if os.name == "nt":
        if current_drive(drive).mount != drive.mount:
            raise ValueError("USB değişti. Hedefi tekrar seç.")
        series = Path(drive.mount) / "Anime" / folder.name
        series.mkdir(parents=True, exist_ok=True)
        yield series
        return
    # Hold a reference to the mount. A disconnected USB must never fall back
    # to the empty mount directory on the computer.
    with ExitStack() as stack:

        def pin(path):
            fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
            stack.callback(os.close, fd)
            return Path("/proc/self/fd") / str(fd)

        base = pin(drive.mount)
        if current_drive(drive).mount != drive.mount or not base.samefile(drive.mount):
            raise ValueError("USB değişti. Hedefi tekrar seç.")
        top = base / "Anime"
        top.mkdir(exist_ok=True)
        secured = pin(top)
        series = secured / folder.name
        series.mkdir(exist_ok=True)
        if series.is_symlink() or series.stat().st_dev != base.stat().st_dev:
            raise ValueError("USB klasörü geçersiz.")
        yield series
