from ..core import FOLDER, resolution
from ..depot import depo_catalog, depo_content
from . import Provider, register


def _probe(anime):
    folders, videos = depo_content(anime.url)
    result = resolution([v.name for v in videos] + [name for _, name, _ in folders])
    if not videos and result == "Belirsiz":
        return "Klasör seç"
    return result


PROVIDER = register(
    Provider(
        key="depo",
        name="Anime Deposu",
        matches=lambda url: url.startswith(FOLDER),
        list_catalog=lambda force=False: depo_catalog(),
        list_sources=lambda anime: depo_content(anime.url)[0],
        list_episodes=lambda anime, source: depo_content(source[2])[1],
        probe_quality=_probe,
    )
)
