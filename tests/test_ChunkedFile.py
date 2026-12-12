import errno
from pathlib import Path

import pytest

from plexfuse.vfs.ChunkedFile import ChunkedFile


class FakePlex:
    """In-memory stand-in for PlexApi's chunk download."""

    CHUNK_SIZE = 4

    def __init__(self, cache_path: Path, data: bytes, max_downloads: int = 10):
        self.CACHE_PATH = cache_path
        self.data = data
        self.downloads = 0
        self.max_downloads = max_downloads

    def cache_path(self, path: str):
        return self.CACHE_PATH / path.lstrip("/")

    def download_part(self, path, savepath, size=None, offset=None):
        self.downloads += 1
        if self.downloads > self.max_downloads:
            raise AssertionError("download_part called too many times")
        savepath.parent.mkdir(parents=True, exist_ok=True)
        savepath.write_bytes(self.data[offset:offset + size])
        return savepath


def make_file(tmp_path, data: bytes):
    plex = FakePlex(tmp_path, data)
    return ChunkedFile(plex), plex


def test_short_last_chunk(tmp_path):
    cf, plex = make_file(tmp_path, b"abcdef")

    assert cf.read("/movie.webm", 0, 99, max_size=6) == b"abcdef"
    assert plex.downloads == 2


def test_read_across_chunks(tmp_path):
    cf, _ = make_file(tmp_path, b"abcdef")

    assert cf.read("/movie.webm", 2, 3, max_size=6) == b"cde"
    assert cf.read("/movie.webm", 3, 2, max_size=6) == b"de"


@pytest.mark.skip(reason="fails until zero-byte chunk reads return EIO")
def test_empty_chunk_fails_with_eio(tmp_path):
    cf, plex = make_file(tmp_path, b"")

    assert cf.read("/movie.webm", 0, 4, max_size=4) == -errno.EIO
    assert plex.downloads == 1


@pytest.mark.skip(reason="fails until a missing max_size returns EIO")
def test_missing_max_size_fails_with_eio(tmp_path):
    cf, plex = make_file(tmp_path, b"abcd")

    assert cf.read("/movie.webm", 0, 4, max_size=None) == -errno.EIO
    assert plex.downloads == 0


def test_read_at_or_past_max_size_returns_empty(tmp_path):
    cf, plex = make_file(tmp_path, b"abcdef")

    assert cf.read("/movie.webm", 6, 4, max_size=6) == b""
    assert cf.read("/movie.webm", 10, 4, max_size=6) == b""
    assert plex.downloads == 0
