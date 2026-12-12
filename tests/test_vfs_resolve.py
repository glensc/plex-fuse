from __future__ import annotations

import pytest

from plexfuse.vfs.PlexVFS import PlexVFS


class FakeLibrary:
    def __init__(self):
        self.section_types = ["movie", "show"]
        self.sections_by_type = {
            "movie": [],
            "show": [],
        }


class FakePlexApi:
    CHUNK_SIZE = 16 * 1024 * 1024

    def __init__(self):
        self.library = FakeLibrary()
        self.section_types = ["movie", "show"]

    def sections_by_type(self, type: str):
        return self.library.sections_by_type.get(type)


def test_vfs_resolve_bogus_library_parent():
    plex = FakePlexApi()
    vfs = PlexVFS(plex)

    # /bogus/movies -> parent bogus not in root section types
    with pytest.raises(KeyError):
        vfs["/bogus/movies"]
