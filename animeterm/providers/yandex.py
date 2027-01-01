from ..adonis import episodes
from ..core import resolution
from ..depot import yandex_rows
from . import Provider, register

PROVIDER = register(
    Provider(
        key="yandex",
        name="Yandex Disk",
        matches=lambda url: url.startswith("https://yadi.sk/"),
        list_catalog=lambda force=False: yandex_rows(),
        list_sources=lambda anime: [
            ("Yandex Disk", resolution([anime.terms]), anime.url)
        ],
        list_episodes=lambda anime, source: episodes(source),
        probe_quality=lambda anime: resolution([anime.terms]),
    )
)
