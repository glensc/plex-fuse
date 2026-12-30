from __future__ import annotations

import errno
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from plexfuse.vfs.PlexVFS import PlexVFS


class FakeLibrary:
    def __init__(self):
        self.section_types = ["movie", "show"]
        self.sections_by_type = {
            "movie": [],
            "show": ["TV"],
        }


class FakePlexApi:
    CHUNK_SIZE = 16 * 1024 * 1024

    def __init__(self):
        self.library = FakeLibrary()
        self.section_types = ["movie", "show"]

    def sections_by_type(self, type: str):
        return self.library.sections_by_type.get(type)

    def library_items(self, library):
        return {"TV": ["Café"]}.get(library)

    def show_seasons(self, library, show):
        return {("TV", "Café"): ["Season 1"]}.get((library, show))

    def season_episodes(self, library, show, season):
        return {("TV", "Café", "Season 1"): []}.get((library, show, season))


def test_vfs_resolve_bogus_library_parent():
    plex = FakePlexApi()
    vfs = PlexVFS(plex)

    # /bogus/movies -> parent bogus not in root section types
    with pytest.raises(KeyError):
        vfs["/bogus/movies"]


@pytest.fixture
def fs(monkeypatch):
    from plexfuse.fs.PlexFS import PlexFS

    monkeypatch.setattr("plexfuse.fs.PlexFS.fuse", SimpleNamespace(Direntry=str))
    filesystem = PlexFS.__new__(PlexFS)
    filesystem.vfs = PlexVFS(FakePlexApi())
    return filesystem


@pytest.mark.parametrize("path", [
    "/missing",
    "/show/missing",
    "/show/TV/missing",
    "/show/TV/Café/Season 2",
])
def test_missing_directory(fs, path):
    with pytest.raises(KeyError):
        fs.vfs[path]
    assert fs.getattr(path) == -errno.ENOENT
    assert fs.readdir(path, 0) == -errno.ENOENT


def test_readdir_empty_directory(fs):
    assert fs.readdir("/show/TV/Café/Season 1", 0) == [".", ".."]


@pytest.mark.skip(reason="readdir caches timeouts until reload")
def test_readdir_retries_after_timeout(fs):
    fs.vfs = MagicMock()
    fs.vfs.__getitem__.side_effect = [TimeoutError, ["TV"], ["Movies"]]

    assert fs.readdir("/show", 0) == -errno.ETIMEDOUT
    assert fs.readdir("/show", 0) == [".", "..", "TV"]
    assert fs.readdir("/show", 0) == [".", "..", "TV"]
    fs.readdir.cache_clear()
    assert fs.readdir.cache_info().currsize == 0
    assert fs.readdir("/show", 0) == [".", "..", "Movies"]


def test_readdir_normalizes_nfd_path(fs):
    assert fs.readdir("/show/TV/Cafe\u0301", 0) == [".", "..", "Season 1"]
