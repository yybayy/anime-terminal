from ..archive import extra_quality, extra_rows, extra_videos
from ..core import MF
from . import Provider, register

PROVIDER = register(
    Provider(
        key="cinnet",
        name="Cinnet Fansub",
        matches=lambda url: url.startswith(MF),
        list_catalog=lambda force=False: [
            r for r in extra_rows() if r.url.startswith(MF)
        ],
        list_sources=lambda anime: [("MediaFire", "", anime.url)],
        list_episodes=lambda anime, source: extra_videos(anime),
        probe_quality=lambda anime: extra_quality(extra_videos(anime)),
    )
)
