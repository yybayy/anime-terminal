from ..archive import english_index, extra_quality, extra_rows, extra_videos
from ..core import IA
from . import Provider, register

PROVIDER = register(
    Provider(
        key="ia",
        name="Internet Archive",
        matches=lambda url: url.startswith(IA),
        list_catalog=lambda force=False: (
            [r for r in extra_rows() if r.url.startswith(IA)] + english_index(force)[0]
        ),
        list_sources=lambda anime: [("Internet Archive", "", anime.url)],
        list_episodes=lambda anime, source: extra_videos(anime),
        probe_quality=lambda anime: extra_quality(extra_videos(anime)),
    )
)
