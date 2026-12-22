from __future__ import annotations

from pathlib import Path
from plexfuse.cache.HttpCache import HttpCache
from requests_cache.policy.expiration import get_url_expiration


def test_http_cache_expiration_order():
    cache = HttpCache(Path("/tmp/test_cache"))
    rules = cache.urls_expire_after

    url_season = "http://localhost:32400/library/sections/1/all?includeGuids=1&type=3"
    url_episode = "http://localhost:32400/library/sections/1/all?includeGuids=1&type=4"
    url_general = "http://localhost:32400/library/sections/1/all?includeGuids=1"

    assert get_url_expiration(url_season, rules) == 60 * 60
    assert get_url_expiration(url_episode, rules) == 60 * 60
    assert get_url_expiration(url_general, rules).days == 1
