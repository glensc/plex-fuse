from __future__ import annotations

import pytest
from plexapi.exceptions import NotFound

from plexfuse.plex.PlexApi import PlexApi
from plexfuse.vfs.entry.SubtitleEntry import SubtitleEntry
from plexfuse.vfs.Playable import Playable


class FakeStream:
    def __init__(self, key):
        self.key = key


class FakePlayable(Playable):
    def __init__(self, subtitles):
        self._subtitles = subtitles

    @property
    def subtitles(self):
        return self._subtitles

    @property
    def timestamps(self):
        return {}


class FakePlexApi(PlexApi):
    def __init__(self, cache_dir, download_error=False):
        self._cache_dir = cache_dir
        self.download_error = download_error
        self.download_called = 0

    def cache_path(self, key):
        return self._cache_dir / key.lstrip("/")

    def download_part(self, key, path, offset=0, size=None):
        self.download_called += 1
        if self.download_error:
            raise NotFound("Not found")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"subtitle content")
        return path


def test_subtitle_entry_raises_file_not_found_on_missing_key(tmp_path):
    plex = FakePlexApi(tmp_path)
    playable = FakePlayable({})
    entry = SubtitleEntry(playable, "missing.srt", plex)

    with pytest.raises(FileNotFoundError):
        _ = entry.path

    with pytest.raises(FileNotFoundError):
        _ = entry.size


def test_subtitle_entry_does_not_cache_failed_download(tmp_path):
    plex = FakePlexApi(tmp_path, download_error=True)
    stream = FakeStream("/library/parts/sub.srt")
    playable = FakePlayable({"sub.srt": stream})
    entry = SubtitleEntry(playable, "sub.srt", plex)

    with pytest.raises(FileNotFoundError):
        _ = entry.path

    # Since it failed and raised FileNotFoundError, path should not be cached successfully
    # or subsequent call tries downloading again
    with pytest.raises(FileNotFoundError):
        _ = entry.path

    assert plex.download_called == 2
