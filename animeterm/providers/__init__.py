"""Modular source provider interface and registry.

Adding a new anime source only requires creating a single module under
``animeterm/providers/`` implementing ``Provider`` and registering it below.
"""

from dataclasses import dataclass
from typing import Any, Callable, List, Optional


@dataclass(frozen=True)
class Provider:
    key: str
    name: str
    matches: Callable[[str], bool]
    list_catalog: Callable[..., Any]
    list_sources: Optional[Callable[[Any], List[Any]]] = None
    list_episodes: Optional[Callable[..., List[Any]]] = None
    probe_quality: Optional[Callable[[Any], str]] = None


REGISTRY = []


def register(prov: Provider) -> Provider:
    REGISTRY[:] = [p for p in REGISTRY if p.key != prov.key]
    REGISTRY.append(prov)
    return prov


def provider_for(url: str) -> Optional[Provider]:
    for prov in REGISTRY:
        if prov.matches(url):
            return prov
    return None


def get_provider(key: str) -> Optional[Provider]:
    for prov in REGISTRY:
        if prov.key == key:
            return prov
    return None


def _load_builtins():
    from . import adonis, archive, cinnet, depot, turkanime, yandex  # noqa: F401


_load_builtins()
