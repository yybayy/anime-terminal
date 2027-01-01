from ..adonis import catalog, episodes, sources
from ..core import FOLDER, IA, MF, SITE, TURKANIME, resolution
from . import Provider, register

PROVIDER = register(
    Provider(
        key="adonis",
        name="Adonis Fansub",
        matches=lambda url: (
            url.startswith(SITE)
            or (
                not url.startswith(("https://yadi.sk/", IA, MF, FOLDER, TURKANIME))
                and url.startswith("https://")
            )
        ),
        list_catalog=lambda force=False: catalog(),
        list_sources=sources,
        list_episodes=lambda anime, source: episodes(source),
        probe_quality=lambda anime: resolution(q for _, q, _ in sources(anime)),
    )
)
