import hashlib
import re
from pathlib import Path

from bs4 import BeautifulSoup

from .core import (
    ERRORS,
    EXT,
    FOLDER,
    Anime,
    Video,
    clean,
    get,
    label,
    norm,
    sort_videos,
)
from .drive import drive_data

# Omit unavailable individual links from the checked archive revision only.
CHECKED_INDEX = "42645ce03416609614d8da29594cff543f2e60fafeb42c3a2d6749bf32ec8400"
EMPTY_DRIVE_FOLDERS = {
    "1-iXwp2FNV2PtOtB8YYeTrX-i-ZuVmUal",
    "15Ikt94zDEhDYpKvO6Z_PaKQaaOfKxDaj",
    "1EFUL-Vc3fDjaLIg6hLfjj56EbS6EAIg5",
    "1GNCLgCrcNSN20nQ0wcrZYFmmffXPTzsE",
    "1HzW4CNw072kflVrLpstAJl6Vsl_2oDMF",
    "1M0jN8CLFgZYi2JtBVGeEKqxFi9q8iTru",
    "1OtGK7cj9HP2ZJDFCtTspt9OiLkwFJe35",
    "1WijiatiZFPSw7AOOWiTS11Y76GRFOUqg",
    "1XzdrvUz3Kg7T95vppAiQ6rhd7HhLeaV5",
    "1_9MCbjVFqQYVlbq0JyoBEEo5doIpqB3t",
    "1aOxcrJVRZlimh-p5KcylVlXeV7gTcHSO",
    "1acaTYa2LdLF38Dvx9IFmUZpfZgCirlap",
    "1ann7lToFRly-nf2dgvQht4NGW63I6Mo7",
    "1cQ8ny-tu9zsddFxn0dM-SKMU3kw90BCS",
    "1eJu_Tek8d4pG_4pLkgK26w8m3hWzL8M_",
    "1g8qQ_lw7vJsKab7pE0Q4Hct8lRoBr3it",
    "1if_txYbUETas4p0zmG9XJxqyWAatXcs5",
    "1qGOhEhZkpSazmCMA8PK_E4oAEQg0obYT",
    "1uOFmvifFjifbVIp_QNC90fiqba0WKlOZ",
    "1vg8jPKYV049MKnjrKVTEEkhQSJ7QpnQK",
    "1vt464p161Nxw0l5oyxTuAfRh6dHZizcP",
    "1wpQnOcLPx7GvC664eit7oa9kYtXwoR6D",
}
DEPO_INDEX = (
    "https://raw.githubusercontent.com/semihV23/AnimeDeposuArsiv/main/README.md"
)

DEPO_PATTERN = r"https://drive\.google\.com/drive/(?:u/\d+/)?folders/([A-Za-z0-9_-]+)"


def embedded_entries(fid):
    page = get("https://drive.google.com/embeddedfolderview", params={"id": fid})
    soup = BeautifulSoup(page.content, "html.parser")
    entries = []
    for a in soup.select("a[href]"):
        match = re.fullmatch(
            r"https://drive\.google\.com/(drive/folders|file/d)/([\w-]+)(?:/view)?(?:\?.*)?",
            a["href"],
        )
        name = label(a, ".flip-entry-title")
        if match and name:
            entries.append((match[2], name, match[1] == "drive/folders", 0))
    return entries


def depo_catalog():
    index = get(DEPO_INDEX).content.decode("utf-8")
    archives, _, titles = index.partition("## Tek Part Olanlar")
    roots = re.findall(DEPO_PATTERN, archives.partition("## Arşivler")[2])
    entries = {}
    failures = 0
    for root in roots[:2]:
        try:
            for fid, name, folder, _ in embedded_entries(root):
                if folder:
                    entries[fid] = name
        except ERRORS:
            failures += 1
    # Only use Drive folders. Never interpret other Markdown as a URL or command.
    for row in titles.partition("## Sezonlara")[0].splitlines():
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        if len(cells) == 2:
            match = re.fullmatch(DEPO_PATTERN, cells[1])
            if match:
                entries.setdefault(match[1], clean(cells[0]))
    # Also include verified live seasonal Drive folders (e.g. Katekyo Hitman Reborn!)
    season_part = titles.partition("## Sezonlara")[2]
    cur_title = ""
    dead_season_ids = {
        "1rd30WpiMHZa7Y01-dXvEwLu4BTUjjTwu",
        "1CCZMC2wuASdKb7xo-T9YOe6YUyohuWlc",
        "1_CNk7sV5I2Xxd51fruP_3rTN1nrc_W_m",
        "1GfhnLlX8mXSXppfOzLqyd5o9my82ifoj",
        "1uqRk9NBLym01dWoW1KT_Lw9F38lF-iTb",
    }
    season_idx = 0
    for row in season_part.splitlines():
        srow = row.strip()
        if srow.startswith("|") and "---" not in srow and "http" not in srow:
            cells = [c.strip() for c in srow.strip("|").split("|")]
            if len(cells) == 1 and cells[0]:
                cur_title = clean(cells[0])
                season_idx = 0
        elif srow.startswith("|") and "drive.google.com" in srow and cur_title:
            m = re.search(DEPO_PATTERN, srow)
            if m and m.group(1) not in dead_season_ids:
                season_idx += 1
                entries.setdefault(m.group(1), f"{cur_title} (Klasör {season_idx})")
    if failures == len(roots) and not entries:
        raise ValueError("Anime Deposu arşivi açılamadı. F5 ile tekrar dene.")
    checked = hashlib.sha256(index.encode()).hexdigest() == CHECKED_INDEX
    rows = []
    for fid, name in entries.items():
        if not name or (checked and fid in EMPTY_DRIVE_FOLDERS):
            continue
        rows.append(
            Anime(
                name,
                "",
                "",
                "Drive",
                FOLDER + fid,
                kind="Arşiv",
                state="Google Drive",
                genres="Dil ve kalite değişebilir",
            )
        )
    if not rows:
        raise ValueError("Arşivde kullanılabilir bağlantı bulunamadı.")
    return sorted(rows, key=lambda a: norm(a.title))


def depo_content(url):
    fid = re.fullmatch(DEPO_PATTERN, url)[1]
    data = drive_data(fid)
    entries = [
        (
            x[0],
            clean(x[2]),
            x[3] == "application/vnd.google-apps.folder",
            int(x[13] or 0),
        )
        for x in data[0] or []
        if re.fullmatch(r"[\w-]+", x[0])
    ]
    if data[1] or len(entries) >= 50:
        extended = embedded_entries(fid)
        if not extended or (data[1] and len(extended) <= len(entries)):
            raise ValueError("Drive tüm dosyaları göstermedi. F5 ile tekrar dene.")
        known = {x[0]: x for x in entries}
        for entry in extended:
            known.setdefault(entry[0], entry)
        entries = list(known.values())
    folders, videos = [], []
    for key, name, folder, n in entries:
        if folder:
            folders.append(("Klasör", name, FOLDER + key))
        elif Path(name).suffix.lower() in EXT:
            videos.append(
                Video(name, n, "https://drive.google.com/uc?export=download&id=" + key)
            )
    if not folders and not videos:
        raise ValueError(
            "Bu arşiv klasöründe erişilebilir video yok. Esc ile geri dön."
        )
    return folders, videos


def depo_view(mode, source, out):
    folders, videos = depo_content(source[2])
    if mode == "sources" and folders:
        if videos:
            folders.insert(0, ("Google Drive", "Bu klasördeki videolar", source[2]))
        out.put(("sources", folders, ""))
        return
    if not videos:
        out.put(("sources", folders, "Klasör değişti. Bir alt klasör seç."))
        return
    src = ("Google Drive", source[1], source[2])
    out.put(("episodes", (src, sort_videos(videos)), ""))


# Public listings checked against Yandex metadata. Resolve short-lived URLs
# only after the user opens the entry.
YADISK = [
    (
        "Boku no Hero Academia S1",
        "https://yadi.sk/d/aQio3xV0mh9hQw",
        "720p",
        "Anime Deposu",
    ),
    ("Date A Live", "https://yadi.sk/d/wHcUf561Q75FrQ", "720p", "Anime Deposu"),
    ("Date A Live II", "https://yadi.sk/d/dCx5aTvU7CEFKw", "720p", "Anime Deposu"),
    ("Dimension W", "https://yadi.sk/d/yhvVvIC9RNYFiA", "720p", "Anime Deposu"),
    ("D.Gray Man Hallow", "https://yadi.sk/d/okaOvxz_dNwzxg", "720p", "Anime Deposu"),
    ("Jikan no Shihaisha", "https://yadi.sk/d/QiU3GC4XxMcn7w", "720p", "Anime Deposu"),
    ("Jormungand S1", "https://yadi.sk/d/Z1qBcTVMuhMK8g", "720p", "Anime Deposu"),
    (
        "Kore wa Zombie Desu ka",
        "https://yadi.sk/d/n54uHnfHiS1aFQ",
        "720p",
        "Anime Deposu",
    ),
    (
        "Naruto Movie 1 – Ninja Clash in the Land of Snow",
        "https://yadi.sk/i/e37xBSlt2ulDfA",
        "720p",
        "Anime Deposu",
    ),
    (
        "Jormungand S2 Perfect Order",
        "https://yadi.sk/d/4N0EhyPGO52Irg",
        "720p",
        "Anime Deposu",
    ),
    (
        "Naruto Sezon 7 [154-178]",
        "https://yadi.sk/d/L3uMy5_F9d32Uw",
        "720p",
        "Anime Deposu",
    ),
    (
        "Naruto Sezon 8 [179-202]",
        "https://yadi.sk/d/GnS4Ac5afuR8NA",
        "720p",
        "Anime Deposu",
    ),
    (
        "Naruto Sezon 9 [203-220]",
        "https://yadi.sk/d/_C1qgIL5RJceCg",
        "720p",
        "Anime Deposu",
    ),
    (
        "Kuroko's Basketball Winter Cup Highlights 3",
        "https://yadi.sk/i/RoeV58_J3HgHxE",
        "1080p",
        "Anime İndir",
    ),
    (
        "Trinity Seven Movie – Eternity Library and Alchemic Girl",
        "https://yadi.sk/i/v9nU7Ud_3FQj8D",
        "1080p",
        "Anime İndir",
    ),
]


def yandex_rows():
    return [
        Anime(name, "", quality, "Yandex", url, state=site, kind="Yandex Disk")
        for name, url, quality, site in YADISK
    ]
