from ..core import TURKANIME
from ..turkanime import turkanime_catalog, turkanime_episodes, turkanime_sources
from . import Provider, register

PROVIDER = register(
    Provider(
        key="turkanime",
        name="TürkAnime Arşivi",
        matches=lambda url: url.startswith(TURKANIME),
        list_catalog=lambda force=False: turkanime_catalog(force)[0],
        list_sources=turkanime_sources,
        list_episodes=turkanime_episodes,
        probe_quality=lambda anime: "1080p / 360p",
    )
)
